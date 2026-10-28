import React, { useState, useRef, useMemo, useEffect } from 'react';
import {
  Network,
  Filter,
  Info,
  ArrowUpRight,
  Compass,
  Search,
  Layers,
  RotateCcw,
  Eye,
  Check,
  ZoomIn,
  ZoomOut,
  LayoutGrid,
  Loader2,
} from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { CLASS_COLORS, readableTextColor } from '../../utils/colorScales';
import { mibigHitScore, mibigHitScoreLabel } from '../../utils/mibigScore';
import { knownClusterHit } from '../../utils/novelty';
import { NO_REASON_RECORDED, miningToolState } from '../../utils/toolStates';
import { NoMibigHitCell } from '../common/MiningToolStates';
import { funbgcsEntryOf, funbgcsEntryTitle, type FunbgcsEntryView } from '../../utils/funbgcs';
import {
  bigscapeCutoff,
  bigscapeVersion,
  singleGenomeRun,
  collapseBgcEdges,
  formatDistance,
  readBigscapeMetadata,
} from '../../utils/bigscapeNetwork';
import { discOverlapsRect, GRAPH_NAVIGATION_KEYS, nextNodeId } from '../../utils/graphNavigation';
import { distanceToRect, placeLabels } from '../../utils/labelPlacement';
import type { Disc, LabelRequest, Rect } from '../../utils/labelPlacement';
import { ACTIVE_EDGE_PX, ACTIVE_STROKE_PX, FOCUS_RING_HALF_WIDTH_PX, ringOffsetPx, ringReachPx } from '../../utils/selectedStroke';
import { REFERENCE_PX_PER_UNIT } from '../../utils/exportFrame';
import { monoTextBox, svgTextMetrics } from '../../utils/svgText';
import type { SvgTextMetrics } from '../../utils/svgText';
import { useSvgPxPerUnit } from '../../utils/useSvgPxPerUnit';
import { ExportButton } from '../common/ExportButton';
import { NoBgcNotice } from '../common/NoBgcNotice';
import { ReferenceHost, useReferenceFrame } from '../common/ReferenceFrame';
import { SvgFocusRing } from '../common/SvgFocusRing';
import { BgcAnnotateLine } from '../annotation/BgcAnnotateCell';
import { BGC_ANNOTATE, stepTitle } from '../../utils/steps';
import { ElementNotComputed } from '../inspector/MobilomeDeepDive';
import { useBgcData } from '../../context/BgcDataContext';
import { ReferenceFamilyTable } from './ReferenceFamilyTable';

interface NetworkNode {
  id: string;
  bgc_id: string;
  label: string;
  cluster_class: string;
  tier: string;
  scaffold: string;
  gcf_id: string;
  /** False for a novel candidate (utils/novelty): no MIBiG hit. */
  has_known_hit: boolean;
  /** FunBGCeX's own FunBGCs entry (T134): not a MIBiG hit, shown beside the hit line. */
  funbgcs: FunbgcsEntryView | null;
  /** The hit's score through `mibigHitScore`; null when the hit carries none. */
  mibig_score: number | null;
  mibig_score_label: string;
  mibig_compound?: string | null;
  family_size: number;
  x: number;
  y: number;
}

/** A real BiG-SCAPE distance between two consolidated BGCs (`metadata.bigscape.edges`, T64). */
interface NetworkEdge {
  source: string;
  target: string;
  distance: number;
  bin: string;
  pairs: number;
  source_gcf: string;
  target_gcf: string;
}

interface GcfClusterMeta {
  gcf_id: string;
  label: string;
  cx: number;
  cy: number;
  count: number;
  dominant_class: string;
  haloR: number;
  /** The direction, in radians (y down), in which the family's label is tried first: outwards in the orbit layout, above in the grid. */
  labelAngle: number;
}

/** The drawing's size in units: the figure is drawn in this `viewBox` and scaled to its container (T187: so is every text). */
const CANVAS_WIDTH = 1100;
const CANVAS_HEIGHT = 900;

/** The radius, in drawing units, of a node in each of its states. The label placement keeps clear of the radius a node can reach. */
const NODE_RADIUS = { base: 8, family: 10, hover: 11, selected: 12 } as const;
/** The largest a node is drawn while it is not the selected one: the active family's node (10) with its glow (+ 4). */
const NODE_OBSTACLE_RADIUS = NODE_RADIUS.family + 4;
/**
 * CSS px from the centre of a node to the outermost pixel of its keyboard focus ring (T225): the ring `ringRadiusOf` draws for a node
 * that has the focus, which grows it to the hover size, so on its own edge at r + 5 units, and for the selected node outside its halo
 * (r + 6 units and `ringOffsetPx(ACTIVE_STROKE_PX)` px, T181), plus the ring's widest stroke, the keyline (T200). It is what the open
 * details drawer must not lie over.
 */
const nodeRingReachPx = (selected: boolean, pxPerUnit: number): number =>
  selected
    ? (NODE_RADIUS.selected + 6) * pxPerUnit + ringReachPx(ACTIVE_STROKE_PX)
    : (NODE_RADIUS.hover + 5) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX;
/** CSS px between a label and the circle or node it names; between a label and any other mark or label; and to the canvas edge. */
const LABEL_GAP_PX = 4;
const LABEL_CLEARANCE_PX = 3;
const LABEL_EDGE_PX = 3;
/** How many lines further from its node than the gap the label of the node the person points at may stand (see `placeLabels`). */
const ACTIVE_LABEL_REACH = [0, 1, 2, 3] as const;

/** Where the labels of one scale go (`layoutLabelsAt`): the metrics they are drawn with, the part of the canvas they may use, what they keep clear of. */
interface LabelLayout {
  metrics: SvgTextMetrics;
  bounds: Rect;
  nodeDiscs: Disc[];
  /** The resting label box of each family, `null` for a family with no room for one. */
  boxes: Map<string, Rect | null>;
}

/**
 * Everything the figure draws that depends on the scale it is drawn at (T202): the live figure's own, measured, or the reference one the
 * export draws (`REFERENCE_PX_PER_UNIT`). The texts and where they go (`textMetrics`, the label boxes), and the scale itself, which sizes
 * the invisible hit circle of a node and the offset of a selected node's focus ring.
 */
interface GcfFrame {
  pxPerUnit: number;
  textMetrics: SvgTextMetrics;
  labelBounds: Rect;
  familyLabelBoxes: Map<string, Rect | null>;
  selectedLabelBox: Rect | null;
  pointedLabelBox: Rect | null;
  activeFamilyBox: Rect | null;
}

export const GcfNetworkGraph: React.FC<{
  onInspectBgc: (id: string) => void;
  navigate?: (route: string) => void;
}> = ({ onInspectBgc, navigate }) => {
  const { report, setSelectedBgcId, isLoading, availableSamples, loadSampleById } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);
  // The export draws a second instance of the SVG at the reference scale (T202, utils/exportFrame), off screen, for one synchronous task.
  const reference = useReferenceFrame();

  // View state & filters
  const [selectedNode, setSelectedNode] = useState<NetworkNode | null>(null);
  const [hoveredNode, setHoveredNode] = useState<NetworkNode | null>(null);
  const [hoveredGcfId, setHoveredGcfId] = useState<string | null>(null);
  const [classFilter, setClassFilter] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [layoutMode, setLayoutMode] = useState<'concentric' | 'grid'>('concentric');

  // Keyboard and assistive-technology access to the nodes (T125). One node is the tab stop (roving
  // tabindex) and the arrows move between nodes; a focused node mirrors the hover styling; the
  // detail panel remembers what opened it so Escape can hand the focus back, and takes the focus
  // itself when a key opened it (T215).
  const [focusedNode, setFocusedNode] = useState<NetworkNode | null>(null);
  // The node whose keyboard focus ring is drawn (T199): set by a keyboard focus only, cleared by the blur and when the node leaves
  // the figure. The ring is a layer of its own after the nodes and the labels (`SvgFocusRing visible`), so no node drawn later and
  // no label covers it.
  const [ringNodeId, setRingNodeId] = useState<string | null>(null);
  const [rovingId, setRovingId] = useState<string | null>(null);
  const [listOpen, setListOpen] = useState<boolean>(false);
  const nodeRefs = useRef<Map<string, SVGGElement>>(new Map());
  const drawerRef = useRef<HTMLDivElement>(null);
  const openerRef = useRef<Element | null>(null);
  // Counts the openings that asked for the focus to move into the panel: a key on a node (Enter, Space) and a click on a list
  // item, even on the node whose panel is already open.
  const [panelFocusRequests, setPanelFocusRequests] = useState<number>(0);

  const bgcs = report.bgcs || [];

  // The consolidation's BiG-SCAPE run: its cutoff and its below-cutoff record pairs, collapsed onto
  // consolidated BGCs (one edge per BGC pair, smallest distance). No edge is ever invented.
  const bigscape = useMemo(() => readBigscapeMetadata(report), [report]);
  const collapsed = useMemo(() => collapseBgcEdges(bigscape?.edges), [bigscape]);
  const cutoff = bigscapeCutoff(bigscape);
  const bigscapeLabel = `BiG-SCAPE${bigscapeVersion(bigscape) ? ` ${bigscapeVersion(bigscape)}` : ''}`;
  // What the dataset says when it holds no BiG-SCAPE record of its own: skipped on request (the consolidation records it), a web job's
  // parameters, or that the report cannot say (T431). Every sentence below is the record's, never a guess at the cause.
  const bigscapeState = miningToolState(report, 'bigscape');
  const bigscapeWhy = bigscapeState.reason ?? NO_REASON_RECORDED;
  const funbgcexState = miningToolState(report, 'funbgcex');

  // 1. Group BGCs into BiG-SCAPE GCF families (singletons, gcf_id null, are not drawn)
  const { allNodes, allEdges, gcfClusters, stats, familiesWithoutEdge } = useMemo(() => {
    if (bgcs.length === 0) {
      return {
        allNodes: [],
        allEdges: [],
        gcfClusters: [],
        stats: {
          totalBgcs: 0,
          totalGcfs: 0,
          clusteredCount: 0,
          edgesOffNetwork: 0,
        },
        familiesWithoutEdge: [],
      };
    }

    const gcfGroups: Record<string, ConsolidatedBGC[]> = {};

    bgcs.forEach((b) => {
      if (b.gcf_id != null) {
        if (!gcfGroups[b.gcf_id]) gcfGroups[b.gcf_id] = [];
        gcfGroups[b.gcf_id].push(b);
      }
    });

    const gcfKeys = Object.keys(gcfGroups).sort();
    const width = CANVAS_WIDTH;
    const height = CANVAS_HEIGHT;
    const center = { x: width / 2, y: height / 2 - 20 };

    const toNode = (b: ConsolidatedBGC, gcfKey: string, familySize: number, nx: number, ny: number): NetworkNode => {
      const hit = knownClusterHit(b);
      return {
        id: b.consolidated_id, bgc_id: b.consolidated_id, label: b.consolidated_id,
        cluster_class: b.consensus_class, tier: b.consensus_tier, scaffold: b.scaffold,
        gcf_id: gcfKey,
        has_known_hit: hit !== null,
        funbgcs: funbgcsEntryOf(b),
        mibig_score: mibigHitScore(hit),
        mibig_score_label: mibigHitScoreLabel(hit),
        mibig_compound: hit?.compound || hit?.description || null,
        family_size: familySize,
        x: Math.max(25, Math.min(width - 25, nx)),
        y: Math.max(25, Math.min(height - 25, ny)),
      };
    };

    const nodesList: NetworkNode[] = [];
    const clustersMeta: GcfClusterMeta[] = [];

    const numGcfs = gcfKeys.length;

    if (layoutMode === 'grid') {
      // ── Grid layout ──────────────────────────────────────────────
      const cols = Math.ceil(Math.sqrt(Math.max(1, numGcfs)));
      const cellW = width / Math.max(1, cols);
      const cellH = height / Math.max(1, Math.ceil(numGcfs / cols));

      gcfKeys.forEach((gcfKey, gIdx) => {
        const members = gcfGroups[gcfKey];
        const r = Math.floor(gIdx / cols);
        const c = gIdx % cols;
        const cx = cellW * c + cellW / 2;
        const cy = cellH * r + cellH / 2;

        const classFreq: Record<string, number> = {};
        members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
        const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';

        const clusterR = Math.max(20, 12 + members.length * 4);
        const haloR = clusterR + 8;

        clustersMeta.push({
          gcf_id: gcfKey,
          label: gcfKey,
          cx,
          cy,
          count: members.length,
          dominant_class: domClass,
          haloR,
          labelAngle: -Math.PI / 2,
        });

        members.forEach((b, mIdx) => {
          const subAngle = (mIdx / members.length) * 2 * Math.PI;
          const nx = members.length === 1 ? cx : cx + clusterR * Math.cos(subAngle);
          const ny = members.length === 1 ? cy : cy + clusterR * Math.sin(subAngle);

          nodesList.push(toNode(b, gcfKey, members.length, nx, ny));
        });
      });

    } else {
      // ── Concentric orbit layout (default) ────────────────────────
      const innerCount = Math.min(6, numGcfs);
      const middleCount = Math.min(12, Math.max(0, numGcfs - innerCount));
      const outerCount = Math.max(0, numGcfs - innerCount - middleCount);

      gcfKeys.forEach((gcfKey, gIdx) => {
        const members = gcfGroups[gcfKey];
        let ringRadius = 135, angle = 0;

        if (gIdx < innerCount) {
          ringRadius = 135;
          angle = (gIdx / innerCount) * 2 * Math.PI;
        } else if (gIdx < innerCount + middleCount) {
          ringRadius = 250;
          const subIdx = gIdx - innerCount;
          angle = (subIdx / Math.max(1, middleCount)) * 2 * Math.PI + 0.25;
        } else {
          ringRadius = 365;
          const subIdx = gIdx - innerCount - middleCount;
          angle = (subIdx / Math.max(1, outerCount)) * 2 * Math.PI + 0.5;
        }

        const cx = center.x + ringRadius * Math.cos(angle);
        const cy = center.y + ringRadius * Math.sin(angle);

        const classFreq: Record<string, number> = {};
        members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
        const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';

        const clusterR = Math.max(20, 12 + members.length * 4.5);
        const haloR = clusterR + 8;

        clustersMeta.push({
          gcf_id: gcfKey,
          label: gcfKey,
          cx,
          cy,
          count: members.length,
          dominant_class: domClass,
          haloR,
          labelAngle: Math.atan2(cy - center.y, cx - center.x),
        });

        members.forEach((b, mIdx) => {
          const subAngle = (mIdx / members.length) * 2 * Math.PI;
          const nx = members.length === 1 ? cx : cx + clusterR * Math.cos(subAngle);
          const ny = members.length === 1 ? cy : cy + clusterR * Math.sin(subAngle);

          nodesList.push(toNode(b, gcfKey, members.length, nx, ny));
        });
      });
    }

    const clusteredCount = nodesList.length;

    // Real BiG-SCAPE edges between drawn BGCs. An edge whose end is a singleton BGC (no GCF ID)
    // has no node to attach to and is only counted.
    const gcfOf = new Map(nodesList.map((n) => [n.id, n.gcf_id]));
    const edgesList: NetworkEdge[] = [];
    let edgesOffNetwork = 0;
    collapsed.edges.forEach((e) => {
      const sourceGcf = gcfOf.get(e.source);
      const targetGcf = gcfOf.get(e.target);
      if (sourceGcf === undefined || targetGcf === undefined) {
        edgesOffNetwork += 1;
        return;
      }
      edgesList.push({ ...e, source_gcf: sourceGcf, target_gcf: targetGcf });
    });
    const familiesWithEdge = new Set(
      edgesList.filter((e) => e.source_gcf === e.target_gcf).map((e) => e.source_gcf)
    );

    return {
      allNodes: nodesList,
      allEdges: edgesList,
      gcfClusters: clustersMeta,
      stats: {
        totalBgcs: bgcs.length,
        totalGcfs: gcfKeys.length,
        clusteredCount,
        edgesOffNetwork,
      },
      familiesWithoutEdge: gcfKeys.filter((k) => !familiesWithEdge.has(k)),
    };
  }, [bgcs, layoutMode, collapsed]);

  // 2. Filter nodes and edges based on user selections
  const { filteredNodes, filteredEdges, classCounts } = useMemo(() => {
    let resultNodes = allNodes;

    if (classFilter !== 'All') {
      resultNodes = resultNodes.filter((n) => n.cluster_class === classFilter);
    }

    if (searchQuery.trim()) {
      const q = searchQuery.trim().toLowerCase();
      resultNodes = resultNodes.filter(
        (n) =>
          n.id.toLowerCase().includes(q) ||
          n.gcf_id.toLowerCase().includes(q) ||
          n.scaffold.toLowerCase().includes(q) ||
          n.cluster_class.toLowerCase().includes(q)
      );
    }

    const visibleNodeIds = new Set(resultNodes.map((n) => n.id));
    const resultEdges = allEdges.filter(
      (e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)
    );

    const counts: Record<string, number> = {};
    allNodes.forEach((n) => {
      counts[n.cluster_class] = (counts[n.cluster_class] || 0) + 1;
    });

    return {
      filteredNodes: resultNodes,
      filteredEdges: resultEdges,
      classCounts: counts,
    };
  }, [allNodes, allEdges, classFilter, searchQuery]);

  // Derive visible clusters based on visible nodes
  const visibleGcfIds = useMemo(() => {
    return new Set(filteredNodes.map((n) => n.gcf_id));
  }, [filteredNodes]);

  const visibleClusters = useMemo(() => {
    return gcfClusters.filter((c) => visibleGcfIds.has(c.gcf_id));
  }, [gcfClusters, visibleGcfIds]);

  // Dynamic Export Legend
  const exportLegend = useMemo(() => {
    const legendItems: Array<{ label: string; color: string }> = [];

    Object.entries(classCounts)
      .sort((a, b) => b[1] - a[1])
      .forEach(([cls, count]) => {
        legendItems.push({
          label: `${cls} Clusters (${count})`,
          color: CLASS_COLORS[cls] || '#64748b',
        });
      });

    if (cutoff !== null && allEdges.length > 0) {
      legendItems.push({
        label: `BiG-SCAPE edge: smallest record-pair distance < ${cutoff}`,
        color: '#64748b',
      });
    }

    return legendItems;
  }, [classCounts, cutoff, allEdges.length]);

  // The selected node's cluster record, for BGC Annotate's summary in the details drawer (T368). A hook: it runs before the early returns.
  const drawerBgc = useMemo(
    () => (selectedNode ? ((report.bgcs || []).find((b) => b.consolidated_id === selectedNode.bgc_id) ?? null) : null),
    [report.bgcs, selectedNode],
  );

  // Edges of the selected BGC, closest first, for the details drawer.
  const selectedEdges = useMemo(() => {
    if (!selectedNode) return [];
    return allEdges
      .filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
      .map((e) => {
        const otherId = e.source === selectedNode.id ? e.target : e.source;
        return { ...e, otherId, otherGcf: e.source === selectedNode.id ? e.target_gcf : e.source_gcf };
      })
      .sort((a, b) => a.distance - b.distance);
  }, [allEdges, selectedNode]);

  // The visible nodes grouped by family, for the list that reaches every node without the graph.
  const nodeFamilies = useMemo(() => {
    const groups = new Map<string, NetworkNode[]>();
    filteredNodes.forEach((n) => {
      const members = groups.get(n.gcf_id);
      if (members) members.push(n);
      else groups.set(n.gcf_id, [n]);
    });
    return [...groups.entries()];
  }, [filteredNodes]);

  const hasDrawing = allNodes.length > 0;
  // Screen pixels per drawing unit (measured, utils/useSvgPxPerUnit): keeps every node's invisible hit circle at 24 CSS px and
  // places the focus ring of the selected node outside its halo, whose stroke is a width in CSS px (T181).
  const pxPerUnit = useSvgPxPerUnit(svgRef, [hasDrawing, isLoading, zoomLevel]);

  // Where each family's label goes (T187). A text is drawn at 12.33 CSS px whatever the figure's scale (`fontSize` of
  // `svgTextMetrics(pxPerUnit)` is 12.33 / pxPerUnit units), which is a box of a few hundred units on a phone: the label is
  // placed by `utils/labelPlacement` (outwards from the family's circle, or around it when something is there) clear of every
  // node and of every other label, inside the visible part of the canvas, and a family that has no room for its label gets
  // none (`null`; the list below the graph, the details drawer, the node's accessible name and the label that appears when the
  // family is pointed at still name it, and a note under the graph counts the ones left out). It depends on the scale, the
  // zoom, the layout and the filters, never on hover or selection, so the labels do not move when the pointer does.
  const layoutLabelsAt = (scale: number): LabelLayout => {
    const metrics = svgTextMetrics(scale);
    const px = metrics.unitsPerPx;
    const windowW = CANVAS_WIDTH / zoomLevel;
    const windowH = CANVAS_HEIGHT / zoomLevel;
    const edge = LABEL_EDGE_PX * px;
    const bounds: Rect = {
      x1: (CANVAS_WIDTH - windowW) / 2 + edge,
      x2: (CANVAS_WIDTH + windowW) / 2 - edge,
      y1: (CANVAS_HEIGHT - windowH) / 2 + edge,
      y2: (CANVAS_HEIGHT + windowH) / 2 - edge,
    };
    const nodeDiscs: Disc[] = filteredNodes.map((n) => ({ x: n.x, y: n.y, r: NODE_OBSTACLE_RADIUS + px }));
    const halos: Disc[] = visibleClusters.map((c) => ({ x: c.cx, y: c.cy, r: c.haloR }));
    // The biggest families first, then by id: the order only decides who gets the room when there is not enough for all.
    const ordered = [...visibleClusters].sort((a, b) => b.count - a.count || (a.gcf_id < b.gcf_id ? -1 : 1));
    const requests: LabelRequest[] = ordered.map((c) => ({
      id: c.gcf_id,
      ...monoTextBox(c.label, metrics),
      anchor: { x: c.cx, y: c.cy, r: c.haloR },
      towards: c.labelAngle,
    }));
    const placed = placeLabels(requests, {
      bounds,
      discs: nodeDiscs,
      soft: halos,
      gap: LABEL_GAP_PX * px,
      clearance: LABEL_CLEARANCE_PX * px,
    });
    const boxes = new Map<string, Rect | null>(ordered.map((c, i) => [c.gcf_id, placed[i]]));
    return { metrics, bounds, nodeDiscs, boxes };
  };
  const labelLayout = useMemo(() => layoutLabelsAt(pxPerUnit), [pxPerUnit, zoomLevel, filteredNodes, visibleClusters]);

  // A panel opened by the keyboard takes the focus (T215): on a phone it lies over the node that opened it (282 x 473 px over a figure
  // 300 x 245 px, T181), so a focus left on the node and its ring would be hidden under author-created content (WCAG 2.2 SC 2.4.11,
  // Focus Not Obscured). The focus goes to the region itself (tabIndex -1, named `Details of <id>`, drawn with its own ring), not to
  // its first control, the Close button: a screen reader announces the name of what the person entered before any control, a key
  // that opened the panel is never aimed at a button that closes it, and it is the one thing the list path already focuses. A
  // panel opened by a click leaves the focus on the node: a pointer gives the node no ring, so there is nothing to hide. Escape
  // closes the panel and hands the focus back to the node.
  useEffect(() => {
    if (panelFocusRequests > 0) drawerRef.current?.focus();
  }, [panelFocusRequests]);

  // A focused node that leaves the figure (a filter, another dataset) fires no blur in Chrome: its ring is cleared when the focus is no
  // longer on the node the ring names (T199).
  useEffect(() => {
    if (ringNodeId === null) return;
    const element = nodeRefs.current.get(ringNodeId);
    if (!element || document.activeElement !== element) setRingNodeId(null);
  }, [ringNodeId, filteredNodes]);

  // Every hook runs above these early returns: a reload renders once without the dataset and
  // again with it, and React needs the same hooks both times (error #310, T83).
  if (isLoading) {
    return (
      <div className="py-24 max-w-2xl mx-auto text-center space-y-4">
        <div className="w-16 h-16 rounded-3xl bg-purple-500/10 dark:bg-purple-500/20 text-purple-600 dark:text-purple-400 flex items-center justify-center mx-auto border border-purple-500/30 shadow-xl animate-pulse">
          <Loader2 className="w-8 h-8 animate-spin" aria-hidden="true" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
          Loading Consolidated Dataset…
        </h2>
        <p className="text-caption text-slate-600 dark:text-slate-400 font-mono">
          Fetching multi-omics BGC annotations, chemical structures, and bioactivities.
        </p>
      </div>
    );
  }

  // A dataset is loaded but no tool called a BGC, so there is no node to draw: say so (T140).
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <NoBgcNotice
        navigate={navigate ?? ((route: string) => { window.location.hash = route; })}
        nothingTo="place in a gene cluster family network"
      />
    );
  }

  // If no dataset is loaded, show clean empty state
  if (bgcs.length === 0) {
    return (
      <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
        <div className="w-20 h-20 rounded-3xl bg-purple-500/10 dark:bg-purple-500/20 text-purple-600 dark:text-purple-400 flex items-center justify-center mx-auto border border-purple-500/30 shadow-xl">
          <Network className="w-10 h-10" />
        </div>
        <div className="space-y-2">
          <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            No Consolidated Dataset Loaded
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
            To explore the Gene Cluster Family (GCF) network and syntenic cluster associations, please upload a fungal genome sequence or launch the pipeline from the Home page.
          </p>
        </div>
        <div>
          <button
            type="button"
            onClick={() => (navigate ? navigate('#/') : (window.location.hash = '#/'))}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white font-black text-sm shadow-lg shadow-purple-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-purple-500 dark:focus-visible:ring-purple-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
          >
            <span>Go to Home (Upload &amp; Execute) &rarr;</span>
          </button>
        </div>

        {availableSamples.length > 0 && (
          <div className="pt-6 border-t border-slate-200 dark:border-slate-800 space-y-3">
            <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              Or load an available processed dataset:
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              {availableSamples.map((s) => (
                <button
                  type="button"
                  key={s.id}
                  onClick={() => loadSampleById(s.id)}
                  className={`inline-flex max-w-full items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-purple-500 hover:bg-purple-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-sm focus-visible:ring-2 focus-visible:ring-purple-500 dark:focus-visible:ring-purple-400 focus-visible:outline-none${s.unreadable ? ' flex-wrap' : ''}`}
                >
                  <span className="text-purple-600 dark:text-purple-400 max-w-full break-words">{s.id}</span>
                  {s.organism && (
                    <span className="font-sans font-normal text-slate-600 dark:text-slate-400 max-w-full break-words">
                      ({s.organism})
                    </span>
                  )}
                  <span className="inline-flex max-w-full items-center gap-2">
                    {s.unreadable && (
                      <span className="font-sans font-normal text-rose-800 dark:text-rose-300 min-w-0 [overflow-wrap:anywhere] text-left">
                        (unreadable: {s.error})
                      </span>
                    )}
                    <span className="text-purple-600 dark:text-purple-400 font-bold">&rarr;</span>
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  // The one tab stop of the graph: the node last focused or opened while it is still drawn, else the first.
  const tabStopId = filteredNodes.some((n) => n.id === rovingId) ? rovingId : filteredNodes[0]?.id;

  const openDetails = (node: NetworkNode, opener: Element | null, moveFocusToPanel: boolean) => {
    openerRef.current = opener;
    setRovingId(node.id);
    setSelectedNode(node);
    if (moveFocusToPanel) setPanelFocusRequests((n) => n + 1);
  };

  // Closing from inside the panel hands the focus back to what opened it (the node, or the list
  // button); closing from a node leaves the focus where it is.
  const closeDetails = (restoreFocus: boolean) => {
    const opener = openerRef.current as (HTMLElement | SVGElement) | null;
    const target =
      opener && opener.isConnected ? opener : selectedNode ? nodeRefs.current.get(selectedNode.id) ?? null : null;
    setSelectedNode(null);
    if (restoreFocus) target?.focus();
  };

  // A node whose ring a KEYBOARD focus draws under the open details drawer closes the drawer (T225), as Escape does: the focus stays
  // on the node, which shows its ring. On a phone the drawer lies over most of the figure (T181, T215) and the focus can come back to
  // a node it covers: Shift+Tab out of the drawer lands on the selected node, and an arrow after a click opened the drawer moves to a
  // neighbour or, at the edge of the graph, stays on the node the pointer focused and turns its ring on. A ring under the drawer shows
  // nowhere where the focus is (WCAG 2.2 SC 2.4.11 Focus Not Obscured). The geometry is read when that happens, from the page: the disc
  // of the ring (the node's centre, the ring's reach) against the drawer's box, so a node the drawer does not cover (every node at
  // 1280 px) keeps it open and the arrows move between nodes with it open. Only a focus and the arrows call this: a pointer press is
  // not a keyboard focus (`:focus-visible` is false), and Tab out of a node the pointer focused must still reach the drawer's own
  // controls.
  const closeDrawerOverFocusedNode = (element: Element, node: NetworkNode) => {
    const drawer = drawerRef.current;
    if (!selectedNode || !drawer || !element.matches(':focus-visible')) return;
    const box = element.getBoundingClientRect();
    const ring = { x: box.left + box.width / 2, y: box.top + box.height / 2, r: nodeRingReachPx(selectedNode.id === node.id, pxPerUnit) };
    if (discOverlapsRect(ring, drawer.getBoundingClientRect())) closeDetails(false);
  };

  const handleNodeKeyDown = (e: React.KeyboardEvent<SVGGElement>, node: NetworkNode) => {
    // A node focused with the mouse has no ring, and Chrome turns `:focus-visible` on at the first key pressed on it (at the keydown
    // itself): the ring appears then, as the CSS ring did before it moved to its layer (T199).
    if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      // opened by the keyboard: the focus goes into the panel, which may lie over this node (T215)
      openDetails(node, e.currentTarget, true);
    } else if (e.key === 'Escape') {
      if (selectedNode) {
        e.preventDefault();
        closeDetails(false);
      }
    } else if (GRAPH_NAVIGATION_KEYS.includes(e.key)) {
      e.preventDefault();
      const next = nextNodeId(filteredNodes, node.id, e.key);
      if (next) nodeRefs.current.get(next)?.focus();
      else closeDrawerOverFocusedNode(e.currentTarget, node);
    }
  };

  const baseWidth = CANVAS_WIDTH;
  const baseHeight = CANVAS_HEIGHT;
  const viewBoxW = baseWidth / zoomLevel;
  const viewBoxH = baseHeight / zoomLevel;
  const viewBoxX = (baseWidth - viewBoxW) / 2;
  const viewBoxY = (baseHeight - viewBoxH) / 2;

  // Active family check
  const activeGcfId = selectedNode?.gcf_id || hoveredNode?.gcf_id || focusedNode?.gcf_id || hoveredGcfId || null;
  // The radius a node is drawn at, in drawing units, from its state: the one place the node and its focus ring read it (T199).
  const radiusOf = (node: NetworkNode): number =>
    selectedNode?.id === node.id
      ? NODE_RADIUS.selected
      : hoveredNode?.id === node.id || focusedNode?.id === node.id
      ? NODE_RADIUS.hover
      : activeGcfId && activeGcfId === node.gcf_id
      ? NODE_RADIUS.family
      : NODE_RADIUS.base;
  // The node that has the ring, found at every render so the ring follows it through a layout change.
  const ringNode = ringNodeId ? filteredNodes.find((n) => n.id === ringNodeId) : undefined;
  // The node whose id label is drawn besides the selected one: the hovered node, else the focused one.
  const labelNode = hoveredNode ?? focusedNode;

  // The labels of what the person is pointing at (T187): the id of the selected node, the id of the hovered or focused one and,
  // when the active family has no room for a resting label, that family's. They are placed after the resting labels, around
  // what they name and clear of the node's own halo and focus ring, and are `force`d: an active state must read, so if
  // nothing is free the label is drawn over whatever is there, as the Track's hovered gene is.
  // The same placement runs for the live figure (its measured scale) and, in `frameAt`, for the reference instance the export draws (T202).
  const frameAt = (scale: number, layout: LabelLayout): GcfFrame => {
    const { metrics: textMetrics, bounds: labelBounds, nodeDiscs, boxes: familyLabelBoxes } = layout;
    const unitsPerPx = textMetrics.unitsPerPx;
    const activeFamily = activeGcfId ? visibleClusters.find((c) => c.gcf_id === activeGcfId) : undefined;
    const activeRequests: Array<LabelRequest & { kind: 'selected' | 'pointed' | 'family' }> = [];
    if (selectedNode) {
      // the node's halo (r + 6) and, drawn outside it for the keyboard, its focus ring, the ring's keyline included (utils/selectedStroke)
      const reach = NODE_RADIUS.selected + 6 + ringReachPx(ACTIVE_STROKE_PX) * unitsPerPx;
      activeRequests.push({
        kind: 'selected',
        id: selectedNode.id,
        ...monoTextBox(selectedNode.id, textMetrics),
        anchor: { x: selectedNode.x, y: selectedNode.y, r: reach },
        towards: -Math.PI / 2,
        force: true,
      });
    }
    if (labelNode && labelNode.id !== selectedNode?.id) {
      // the node grown to its hover size and the focus ring drawn at r + 5, as wide as its widest stroke (the keyline)
      const reach = NODE_RADIUS.hover + 5 + FOCUS_RING_HALF_WIDTH_PX * unitsPerPx;
      activeRequests.push({
        kind: 'pointed',
        id: labelNode.id,
        ...monoTextBox(labelNode.id, textMetrics),
        anchor: { x: labelNode.x, y: labelNode.y, r: reach },
        towards: -Math.PI / 2,
        force: true,
      });
    }
    if (activeFamily && !familyLabelBoxes.get(activeFamily.gcf_id)) {
      activeRequests.push({
        kind: 'family',
        id: activeFamily.gcf_id,
        ...monoTextBox(activeFamily.label, textMetrics),
        anchor: { x: activeFamily.cx, y: activeFamily.cy, r: activeFamily.haloR },
        towards: activeFamily.labelAngle,
        force: true,
      });
    }
    const activeBoxes = placeLabels(activeRequests, {
      bounds: labelBounds,
      discs: nodeDiscs,
      boxes: [...familyLabelBoxes.values()].filter((box): box is Rect => box !== null),
      gap: LABEL_GAP_PX * unitsPerPx,
      clearance: LABEL_CLEARANCE_PX * unitsPerPx,
      // an id is as wide as 19 characters (141 px): it may stand up to three lines from its node to find room, the only id label there is
      reach: ACTIVE_LABEL_REACH,
    });
    const activeBoxOf = (kind: 'selected' | 'pointed' | 'family'): Rect | null => {
      const at = activeRequests.findIndex((request) => request.kind === kind);
      return at < 0 ? null : activeBoxes[at];
    };
    return {
      pxPerUnit: scale,
      textMetrics,
      labelBounds,
      familyLabelBoxes,
      selectedLabelBox: activeBoxOf('selected'),
      pointedLabelBox: activeBoxOf('pointed'),
      activeFamilyBox: activeBoxOf('family'),
    };
  };
  const frame = frameAt(pxPerUnit, labelLayout);
  const { labelBounds, familyLabelBoxes } = frame;
  const centreOf = (box: Rect) => ({ x: (box.x1 + box.x2) / 2, y: (box.y1 + box.y2) / 2 });
  // The families whose circle is in the visible part of the canvas (zoomed in, most of them are off screen and need no label), and
  // those of them that have no room for theirs.
  const familiesInView = visibleClusters.filter((c) => distanceToRect(labelBounds, c.cx, c.cy) < c.haloR);
  const leftOutFamilies = familiesInView.filter((c) => !familyLabelBoxes.get(c.gcf_id));
  // The reference instance, placed at the reference scale from the same state (T202): drawn only while the export holds it.
  const referenceFrame = reference.active ? frameAt(REFERENCE_PX_PER_UNIT, layoutLabelsAt(REFERENCE_PX_PER_UNIT)) : null;

  // What the page may say about the run: the cutoff only when the run recorded one (BiG-SCAPE's
  // rule is distance < cutoff), the skip reason when it was skipped, else that there is no run.
  const runCaption =
    bigscape?.status === 'completed'
      ? `${bigscapeLabel} families${cutoff !== null ? ` · an edge is a record pair with distance < ${cutoff}` : ''}`
      : bigscape?.status === 'skipped'
      ? `BiG-SCAPE skipped: ${bigscape.reason ?? NO_REASON_RECORDED}`
      : bigscapeState.kind === 'skipped'
      ? `BiG-SCAPE skipped: ${bigscapeWhy}`
      : `No BiG-SCAPE record in this dataset: ${bigscapeWhy}`;
  // One genome (T451, decision 56): BiG-SCAPE's families are the same locus seen by two tools, not GCFs; the page says so in the producer's words
  // and shows the MIBiG reference families instead
  const singleGenome = singleGenomeRun(bigscape);
  const noFamiliesText = singleGenome
    ? singleGenome.reason ?? NO_REASON_RECORDED
    : bigscape?.status === 'completed'
      ? `${bigscapeLabel} ran on ${bigscape.records_staged ?? 'the'} staged candidate records and placed none of the ${bgcs.length} consolidated BGCs in a family${cutoff !== null ? ` at cutoff ${cutoff}` : ''}, so every BGC is a singleton. A family forms only from record pairs whose distance is below the cutoff.`
      : bigscape?.status === 'skipped'
      ? `BiG-SCAPE was skipped for this dataset (${bigscape.reason ?? NO_REASON_RECORDED}), so no BGC has a GCF ID and there is no distance to draw.`
      : `${bigscapeWhy} No BGC has a GCF ID, so there is no family to draw and no distance.`;

  // The SVG of the network at one frame (T202): the live figure's (`frame`, its measured scale) in the page, and the reference instance's
  // (`REFERENCE_PX_PER_UNIT`) in the host the export draws while it reads it. Both are the same JSX from the same state, so the file is the figure
  // the page shows, laid out at the scale the file is shown at. The reference instance registers no node ref (the live ones are the keyboard's) and
  // draws no focus ring (a keyboard state of the page, not part of the figure).
  const renderSvg = (frame: GcfFrame, mode: 'live' | 'reference') => {
    const live = mode === 'live';
    const { pxPerUnit, textMetrics, familyLabelBoxes, selectedLabelBox, pointedLabelBox, activeFamilyBox } = frame;
    // The ring is drawn outside the node. A selected node's is outside its halo, whose stroke is a width in CSS px: the offset is in px
    // as well, so it follows the figure's scale (T181; at r + 9 it was 3 units, 0.8 px at 390 px, from a halo it then covered).
    const ringRadiusOf = (node: NetworkNode): number =>
      selectedNode?.id === node.id ? radiusOf(node) + 6 + ringOffsetPx(ACTIVE_STROKE_PX) / pxPerUnit : radiusOf(node) + 5;
    return (
      <svg
        ref={live ? svgRef : reference.svgRef}
        width={live ? '100%' : viewBoxW}
        height={live ? '100%' : viewBoxH}
        viewBox={`${viewBoxX} ${viewBoxY} ${viewBoxW} ${viewBoxH}`}
        className={`select-none font-sans overflow-visible${live ? ' w-full h-full' : ''}`}
        role="group"
        aria-label={`GCF network: ${filteredNodes.length} BGC node${filteredNodes.length === 1 ? '' : 's'} in ${visibleClusters.length} famil${visibleClusters.length === 1 ? 'y' : 'ies'}`}
        aria-describedby="gcf-network-keyboard-help"
      >
        {/* Background */}
        <rect x={0} y={0} width={baseWidth} height={baseHeight} fill="transparent" className="fill-slate-50 dark:fill-[#06090e]" />

        {/* GCF Family Boundary Circles (Rendered in background behind nodes and edges) */}
        <g>
          {visibleClusters.map((cluster) => {
            const isClusterActive = activeGcfId === cluster.gcf_id;

            return (
              <circle
                key={`cluster_circle_${cluster.gcf_id}`}
                cx={cluster.cx}
                cy={cluster.cy}
                r={cluster.haloR}
                fill={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                fillOpacity={isClusterActive ? 0.16 : 0.04}
                stroke={isClusterActive ? undefined : '#8b5cf6'}
                strokeWidth={isClusterActive ? ACTIVE_STROKE_PX : 1}
                vectorEffect={isClusterActive ? 'non-scaling-stroke' : undefined}
                strokeDasharray={isClusterActive ? 'none' : '4 4'}
                className={`cursor-pointer transition-all duration-150 pointer-events-auto${isClusterActive ? ' stroke-cyan-700 dark:stroke-cyan-500' : ''}`}
                onMouseEnter={() => setHoveredGcfId(cluster.gcf_id)}
                onMouseLeave={() => setHoveredGcfId(null)}
                aria-hidden="true"
              />
            );
          })}
        </g>

        {/* Edges: real BiG-SCAPE distances (Rendered in front of family circles). Dashed: the two
            BGCs carry different GCF IDs. */}
        <g>
          {filteredEdges.map((e) => {
            const src = filteredNodes.find((n) => n.id === e.source);
            const tgt = filteredNodes.find((n) => n.id === e.target);
            if (!src || !tgt) return null;

            const isEdgeActive =
              (activeGcfId !== null && (activeGcfId === e.source_gcf || activeGcfId === e.target_gcf)) ||
              selectedNode?.id === src.id ||
              selectedNode?.id === tgt.id;

            return (
              <line
                key={`edge_${e.source}_${e.target}`}
                x1={src.x}
                y1={src.y}
                x2={tgt.x}
                y2={tgt.y}
                stroke={isEdgeActive ? '#0891b2' : '#64748b'}
                className={
                  isEdgeActive
                    ? 'stroke-cyan-600 dark:stroke-cyan-400'
                    : 'stroke-slate-500 dark:stroke-slate-400'
                }
                strokeWidth={isEdgeActive ? ACTIVE_EDGE_PX : 1.25}
                vectorEffect={isEdgeActive ? 'non-scaling-stroke' : undefined}
                strokeDasharray={e.source_gcf === e.target_gcf ? undefined : '5 4'}
              >
                <title>
                  {`${e.source} – ${e.target}: BiG-SCAPE distance ${formatDistance(e.distance)} (bin ${e.bin})`}
                </title>
              </line>
            );
          })}
        </g>

        {/* Nodes (Rendered in front of family circles and edges) */}
        <g>
          {filteredNodes.map((node) => {
            const isSelected = selectedNode?.id === node.id;
            const isFamilyActive = activeGcfId && activeGcfId === node.gcf_id;
            const classColor = CLASS_COLORS[node.cluster_class] || '#64748b';

            const r = radiusOf(node);
            // The invisible hit circle: 24 CSS px across at any zoom (12.5 px radius, in drawing units),
            // never smaller than the drawn node; the drawn circle stays 16 px.
            const hitRadius = Math.min(48, Math.max(r + 2, 12.5 / pxPerUnit));

            return (
              <g
                key={node.id}
                ref={
                  live
                    ? (element) => {
                        if (element) nodeRefs.current.set(node.id, element);
                        else nodeRefs.current.delete(node.id);
                      }
                    : undefined
                }
                role="button"
                tabIndex={node.id === tabStopId ? 0 : -1}
                aria-label={`${node.id}, ${node.cluster_class}, ${node.gcf_id} (${node.family_size} member${node.family_size > 1 ? 's' : ''})`}
                aria-expanded={isSelected}
                aria-controls={isSelected ? 'gcf-node-details' : undefined}
                onClick={(e) => openDetails(node, e.currentTarget, false)}
                onKeyDown={(e) => handleNodeKeyDown(e, node)}
                onFocus={(e) => {
                  setFocusedNode(node);
                  setRovingId(node.id);
                  setRingNodeId(e.currentTarget.matches(':focus-visible') ? node.id : null);
                  closeDrawerOverFocusedNode(e.currentTarget, node);
                }}
                onBlur={() => {
                  setFocusedNode(null);
                  setRingNodeId((id) => (id === node.id ? null : id));
                }}
                onMouseEnter={() => setHoveredNode(node)}
                onMouseLeave={() => setHoveredNode(null)}
                className="cursor-pointer svg-own-focus-ring"
              >
                {/* Hit target (T125): transparent, so the node stays 16 px and its target 24 px */}
                <circle cx={node.x} cy={node.y} r={hitRadius} fill="transparent" />

                {/* Active Family Glow */}
                {isFamilyActive && !isSelected && (
                  <circle
                    cx={node.x}
                    cy={node.y}
                    r={r + 4}
                    fill="#06b6d4"
                    fillOpacity={0.2}
                    strokeWidth={ACTIVE_STROKE_PX}
                    vectorEffect="non-scaling-stroke"
                    className="stroke-cyan-700 dark:stroke-cyan-500"
                  />
                )}

                {/* Selected Node Halo (T174). Its ring was a cyan-500 hex attribute: 2.32:1 on the light canvas, and an
                    attribute has no `dark:` pair. It is the class pair now: cyan-700 on the light canvas (5.12:1), cyan-500
                    on the dark one (8.2:1). The node is also larger (12 against 8), its id is printed above it and its
                    details drawer is open. */}
                {isSelected && (
                  <circle
                    cx={node.x}
                    cy={node.y}
                    r={r + 6}
                    fill="#06b6d4"
                    fillOpacity={0.25}
                    strokeWidth={ACTIVE_STROKE_PX}
                    vectorEffect="non-scaling-stroke"
                    className="stroke-cyan-700 dark:stroke-cyan-500"
                  />
                )}

                {/* Base Circle */}
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={r}
                  fill={classColor}
                  stroke={isSelected ? '#ffffff' : '#0f172a'}
                  strokeWidth={isSelected ? 3 : 1}
                  className="transition-all duration-150"
                />
              </g>
            );
          })}
        </g>

        {/* Permanent GCF Labels across all clusters - Rendered in front of circles, edges, and nodes. Each text is 12.33 CSS px
            high at any scale (`fontSize` and the halo are `svgTextMetrics(pxPerUnit)`, T187) and sits in the box
            `utils/labelPlacement` gave its family; a family with no room for one has no text here (see the note under the
            graph) unless it is the one the person points at. */}
        <g className="select-none pointer-events-none" aria-hidden="true">
          {visibleClusters.map((cluster) => {
            const isClusterActive = activeGcfId === cluster.gcf_id;
            const box = familyLabelBoxes.get(cluster.gcf_id) ?? (isClusterActive ? activeFamilyBox : null);
            if (!box) return null;
            const at = centreOf(box);

            return (
              <text
                key={`cluster_label_${cluster.gcf_id}`}
                x={at.x}
                y={at.y}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize={textMetrics.fontSize}
                fontWeight="800"
                fontFamily="'JetBrains Mono', Menlo, monospace"
                fill="#0e7490"
                stroke="white"
                strokeWidth={textMetrics.halo}
                strokeLinejoin="round"
                paintOrder="stroke fill"
                className={
                  isClusterActive
                    ? 'fill-cyan-800 dark:fill-cyan-300 stroke-white dark:stroke-slate-950 drop-shadow-md'
                    : 'fill-cyan-700 dark:fill-cyan-300 stroke-white dark:stroke-slate-950 drop-shadow-sm'
                }
              >
                {cluster.gcf_id}
              </text>
            );
          })}
        </g>

        {/* Active BGC ID Labels - Strictly rendered on hover or selection of a node, in front of the nodes and the family labels,
            outside the node's halo and focus ring (T187); only the focus ring layer below is drawn after them (T199) */}
        <g className="select-none pointer-events-none" aria-hidden="true">
          {selectedNode && selectedLabelBox && (
            <text
              x={centreOf(selectedLabelBox).x}
              y={centreOf(selectedLabelBox).y}
              textAnchor="middle"
              dominantBaseline="central"
              fontSize={textMetrics.fontSize}
              fontWeight="800"
              fill="#0e7490"
              stroke="white"
              strokeWidth={textMetrics.halo}
              strokeLinejoin="round"
              paintOrder="stroke fill"
              className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-md"
              fontFamily="'JetBrains Mono', Menlo, monospace"
            >
              {selectedNode.id}
            </text>
          )}
          {labelNode && labelNode.id !== selectedNode?.id && pointedLabelBox && (
            <text
              x={centreOf(pointedLabelBox).x}
              y={centreOf(pointedLabelBox).y}
              textAnchor="middle"
              dominantBaseline="central"
              fontSize={textMetrics.fontSize}
              fontWeight="800"
              fill="#0e7490"
              stroke="white"
              strokeWidth={textMetrics.halo}
              strokeLinejoin="round"
              paintOrder="stroke fill"
              className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-md"
              fontFamily="'JetBrains Mono', Menlo, monospace"
            >
              {labelNode.id}
            </text>
          )}
        </g>

        {/* Keyboard focus ring of a node (T199): the last layer of the figure, after the nodes, the labels and the active labels, so
            nothing drawn later covers it (the ring was inside the node's own <g> and every later node, with the 2 px stroke of its
            family glow, painted over the part of it that it reached). Two-tone, both themes (components/common/SvgFocusRing). A
            selected node's is drawn outside its halo (`ringRadiusOf`, T181). The ring draws only for a keyboard focus (`ringNodeId`). */}
        {live && ringNode && <SvgFocusRing visible cx={ringNode.x} cy={ringNode.y} r={ringRadiusOf(ringNode)} />}
      </svg>
    );
  };

  // With no family there is no node to draw, filter, list or export (T431, decision 52: no empty component): the page says what the dataset
  // records about BiG-SCAPE and shows nothing else, not a canvas, a search box, a class chart and a legend with nothing in them.
  if (allNodes.length === 0) {
    return (
      <section
        aria-labelledby="gcf-no-families-heading"
        data-testid="gcf-no-families"
        data-bigscape-state={bigscapeState.kind}
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-6 shadow-sm space-y-3"
      >
        <div className="flex items-start gap-3">
          <div className="p-2 rounded-xl bg-purple-500/10 border border-purple-500/30 text-purple-700 dark:text-purple-300 shrink-0">
            <Network className="w-5 h-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 space-y-1">
            <h3 id="gcf-no-families-heading" className="text-base sm:text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight">
              No Gene Cluster Families
            </h3>
            <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed [overflow-wrap:anywhere]">{noFamiliesText}</p>
          </div>
        </div>
        {singleGenome && <ReferenceFamilyTable report={report} />}
        <button
          type="button"
          onClick={() => (navigate ? navigate('#/bgcs') : (window.location.hash = '#/bgcs'))}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-purple-700 hover:bg-purple-800 text-white font-semibold text-xs transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none shadow-sm"
        >
          <span>Explore BGCs in Table View &rarr;</span>
        </button>
      </section>
    );
  }

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm dark:shadow-xl backdrop-blur-md space-y-4">
      {/* Header & Controls */}
      <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-slate-800/80">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <div className="p-2 rounded-xl bg-purple-500/10 border border-purple-500/30 text-purple-600 dark:text-purple-400">
              <Network className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base sm:text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight">
                  GCF Network
                </h3>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                {runCaption}
              </p>
              <p id="gcf-network-keyboard-help" className="text-caption text-slate-700 dark:text-slate-300 mt-0.5">
                Keyboard: Tab focuses a node, the arrow keys move between nodes, Enter or Space opens its details,
                Escape closes them. The list below the graph reaches every node too.
              </p>
            </div>
          </div>
        </div>

        {/* Action Controls & Filters */}
        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto">
          {/* Quick Search */}
          <div className="relative flex-1 sm:flex-none sm:w-44">
            <Search className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search BGC or GCF..."
              aria-label="Search BGC or GCF"
              className="w-full pl-8 pr-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 font-mono"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200 text-xs cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                ✕
              </button>
            )}
          </div>

          {/* Layout Mode Selector */}
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 p-0.5 bg-slate-100 dark:bg-dark-950 text-xs font-medium">
            <button
              type="button"
              onClick={() => setLayoutMode('concentric')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 ${
                layoutMode === 'concentric'
                  ? 'bg-white dark:bg-dark-800 text-cyan-700 dark:text-cyan-300 font-bold shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Concentric Orbit Layout — GCFs arranged in concentric rings by family size"
              aria-label="Orbits: concentric orbit layout"
            >
              Orbits
            </button>
            <button
              type="button"
              onClick={() => setLayoutMode('grid')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 ${
                layoutMode === 'grid'
                  ? 'bg-white dark:bg-dark-800 text-cyan-700 dark:text-cyan-300 font-bold shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Grid Matrix Layout — GCF families arranged in a regular grid"
              aria-label="Grid matrix layout"
            >
              <LayoutGrid className="w-3 h-3" />
              <span>Grid</span>
            </button>
          </div>

          {/* Biosynthetic Class Filter */}
          <select
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            aria-label="Filter by biosynthetic class"
            className="px-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-700 dark:text-slate-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer shadow-sm"
          >
            <option value="All">All Classes ({allNodes.length})</option>
            {Object.keys(classCounts).map((c) => (
              <option key={c} value={c}>
                {c} ({classCounts[c]})
              </option>
            ))}
          </select>

          {/* Publication Export Button */}
          <ExportButton
            targetRef={svgRef}
            referenceFrame={reference.control}
            filename={`gcf_network_${report.sample_id}`}
            size="sm"
            title={`Gene Cluster Family (GCF) Network • ${report.sample_id}`}
            subtitle={`${runCaption} • ${filteredNodes.length} BGC nodes, ${filteredEdges.length} BiG-SCAPE edges, ${stats.totalGcfs} GCF families`}
            metadata={`FunSuite-BGC-Map • Sample: ${report.sample_id}`}
            legend={exportLegend}
          />
        </div>
      </div>

      {/* Main Maxed Viewport Network Canvas */}
      <div className="relative overflow-hidden rounded-xl bg-slate-50/70 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 p-2 shadow-inner h-[calc(100vh-180px)] min-h-[700px] w-full flex items-center justify-center">
        <>
            {/* No invented edges: say so when the families have no recorded distance at all. And say it when a family's label
                has no room at this size (T187): the label is left out, never drawn over a node or another label. */}
            {(allEdges.length === 0 || leftOutFamilies.length > 0) && (
              <div className="absolute bottom-4 left-4 right-4 sm:right-auto z-10 max-w-md flex flex-col gap-2">
                {allEdges.length === 0 && (
                  <div className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white/95 dark:bg-dark-900/95 px-3 py-2 text-xs text-slate-700 dark:text-slate-300 shadow-md">
                    {bigscape?.status === 'completed'
                      ? 'No BiG-SCAPE edge links two drawn BGCs: the families are drawn without edges.'
                      : `No BiG-SCAPE distances in this dataset (${bigscapeWhy}): the families are drawn without edges.`}
                  </div>
                )}
                {leftOutFamilies.length > 0 && (
                  <p
                    id="gcf-left-out-labels"
                    className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white/95 dark:bg-dark-900/95 px-3 py-2 text-xs text-slate-700 dark:text-slate-300 shadow-md"
                  >
                    {leftOutFamilies.length} of {familiesInView.length} family label
                    {familiesInView.length === 1 ? '' : 's'} left out for lack of room at this size. Zoom in, point at
                    a family, or use the list below the graph to read {leftOutFamilies.length === 1 ? 'its name' : 'their names'}.
                  </p>
                )}
              </div>
            )}

            {/* A filter that excludes every node leaves the canvas with nothing in it: say so on the canvas (T431) */}
            {filteredNodes.length === 0 && (
              <p
                role="status"
                data-testid="gcf-no-match"
                className="absolute left-1/2 top-1/2 z-10 w-[min(28rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white/95 dark:bg-dark-900/95 px-3 py-2 text-center text-xs text-slate-700 dark:text-slate-300 shadow-md"
              >
                No BGC matches the active filters, so no node is drawn. Clear the search box or choose All Classes to see the families again.
              </p>
            )}

            {/* Floating Zoom Controls Overlay */}
        <div className="absolute top-4 left-4 z-10 flex items-center gap-1 bg-white/90 dark:bg-dark-900/90 border border-slate-200 dark:border-slate-800 rounded-xl p-1 shadow-md backdrop-blur-md">
          <button
            type="button"
            onClick={() => setZoomLevel((prev) => Math.min(3.0, prev + 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Zoom In (+)"
            aria-label="Zoom in network view"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoomLevel((prev) => Math.max(0.5, prev - 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Zoom Out (-)"
            aria-label="Zoom out network view"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoomLevel(1)}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Reset Zoom (100%)"
            aria-label="Reset network zoom"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <span className="px-2 py-0.5 text-xs font-mono font-bold text-slate-600 dark:text-slate-400 border-l border-slate-200 dark:border-slate-800">
            {Math.round(zoomLevel * 100)}%
          </span>
        </div>

        {renderSvg(frame, 'live')}

        {/* Selected Node Details Drawer */}
        {selectedNode && (
          <div
            id="gcf-node-details"
            ref={drawerRef}
            role="region"
            aria-label={`Details of ${selectedNode.id}`}
            tabIndex={-1}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault();
                closeDetails(true);
              }
            }}
            className="absolute top-4 right-4 left-4 sm:left-auto sm:w-80 rounded-2xl bg-white/95 dark:bg-dark-900/95 border border-slate-200 dark:border-slate-700 shadow-2xl p-4 backdrop-blur-md text-xs space-y-3 z-20 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-2.5">
              <div className="flex items-center gap-1.5">
                <Network className="w-4 h-4 text-purple-500" />
                <span className="font-mono font-bold text-slate-900 dark:text-cyan-300 text-xs">
                  {selectedNode.id}
                </span>
              </div>
              <button
                type="button"
                onClick={() => closeDetails(true)}
                className="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-white p-1 cursor-pointer rounded-md focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                title="Close"
                aria-label="Close details"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2">
              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">BiG-SCAPE GCF:</span>
                <span className="font-mono font-bold text-purple-700 dark:text-purple-300 px-2 py-0.5 rounded-md bg-purple-500/10 border border-purple-500/30">
                  {selectedNode.gcf_id} ({selectedNode.family_size} member{selectedNode.family_size > 1 ? 's' : ''})
                </span>
              </div>

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">Biosynthetic Class:</span>
                <span
                  className="font-semibold px-2 py-0.5 rounded-md text-caption"
                  style={{
                    backgroundColor: CLASS_COLORS[selectedNode.cluster_class] || '#64748b',
                    color: readableTextColor(CLASS_COLORS[selectedNode.cluster_class] || '#64748b'),
                  }}
                >
                  {selectedNode.cluster_class}
                </span>
              </div>

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">Consensus Tier:</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200 font-mono">
                  {selectedNode.tier}
                </span>
              </div>

              <div className="flex justify-between items-start py-0.5 gap-2" data-testid="gcf-drawer-annotate">
                <span className="text-slate-600 dark:text-slate-400 shrink-0">{stepTitle(BGC_ANNOTATE)}:</span>
                {drawerBgc ? <BgcAnnotateLine bgc={drawerBgc} /> : <span className="italic text-slate-600 dark:text-slate-400">No cluster record</span>}
              </div>

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">Genomic Scaffold:</span>
                <span className="font-mono text-slate-700 dark:text-slate-300 truncate max-w-[150px]">
                  {selectedNode.scaffold}
                </span>
              </div>

              <div className="flex justify-between items-center py-0.5 gap-2">
                <span className="text-slate-600 dark:text-slate-400 shrink-0">MIBiG hit:</span>
                {selectedNode.has_known_hit ? (
                  <span
                    className="font-semibold text-emerald-700 dark:text-emerald-400 text-right truncate max-w-[170px]"
                    title={`${selectedNode.mibig_compound ?? 'Known cluster'} • ${
                      selectedNode.mibig_score !== null ? `${Math.round(selectedNode.mibig_score)}% ` : ''
                    }${selectedNode.mibig_score_label}`}
                  >
                    {selectedNode.mibig_score !== null ? `${Math.round(selectedNode.mibig_score)}%` : 'score not reported'}
                    {selectedNode.mibig_compound && (
                      <span className="text-caption font-normal text-slate-600 dark:text-slate-300 ml-1">
                        ({selectedNode.mibig_compound})
                      </span>
                    )}
                  </span>
                ) : (
                  <NoMibigHitCell report={report} pointToPage={false} />
                )}
              </div>

              {/* FunBGCeX's Similar BGC (T431): its entry, or what FunBGCeX did when it gave this BGC none */}
              <div className="flex justify-between items-center py-0.5 gap-2">
                <span className="text-slate-600 dark:text-slate-400 shrink-0">FunBGCs entry:</span>
                {selectedNode.funbgcs ? (
                  <span
                    className="font-mono text-slate-700 dark:text-slate-300 text-right truncate max-w-[170px] cursor-help"
                    title={funbgcsEntryTitle(selectedNode.funbgcs.entry)}
                  >
                    {selectedNode.funbgcs.entry.accession}
                  </span>
                ) : (
                  <span className="italic text-slate-700 dark:text-slate-300 text-right" title={funbgcexState.reason ?? undefined}>
                    {funbgcexState.kind === 'ran' || funbgcexState.kind === 'ran_empty' ? 'None recorded for this BGC' : `FunBGCeX: ${funbgcexState.word}`}
                  </span>
                )}
              </div>
            </div>

            {/* Real BiG-SCAPE distances of this BGC, closest first */}
            <div className="space-y-1.5 border-t border-slate-200 dark:border-slate-800 pt-2.5">
              <span className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400 block">
                BiG-SCAPE distances
              </span>
              {selectedEdges.length > 0 ? (
                <ul
                  aria-label={`BiG-SCAPE distances of ${selectedNode.id}, closest first (scrolls when long)`}
                  tabIndex={0}
                  className="space-y-1 max-h-32 overflow-y-auto rounded-md focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                >
                  {selectedEdges.map((e) => (
                    <li key={e.otherId} className="flex justify-between items-center gap-2 font-mono">
                      <span className="text-slate-700 dark:text-slate-300 truncate" title={e.otherId}>
                        {e.otherId}
                        {e.otherGcf !== selectedNode.gcf_id && (
                          <span className="font-sans text-caption text-slate-600 dark:text-slate-400 ml-1">({e.otherGcf})</span>
                        )}
                      </span>
                      <span className="font-bold text-slate-900 dark:text-slate-100 shrink-0">{formatDistance(e.distance)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-slate-600 dark:text-slate-400 italic leading-relaxed">
                  {bigscape?.status === 'completed'
                    ? `No BiG-SCAPE edge links this BGC to another consolidated BGC.`
                    : `No BiG-SCAPE distances in this dataset: ${bigscapeWhy}`}
                </p>
              )}
              {familiesWithoutEdge.includes(selectedNode.gcf_id) && (
                <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                  No edge is recorded between the consolidated BGCs of {selectedNode.gcf_id}, so the family is drawn without one.
                </p>
              )}
            </div>

            <button
              type="button"
              onClick={() => onInspectBgc(selectedNode.bgc_id)}
              className="mt-4 w-full py-2 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white font-medium text-xs rounded-lg shadow-md transition-all cursor-pointer flex items-center justify-center gap-1.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
            >
              <span>Inspect BGC in Visualizer</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
        </>
      </div>

      {/* The same nodes as a list: a way to reach every node and its details without the graph (T125) */}
      <details
        open={listOpen}
        onToggle={(e) => setListOpen(e.currentTarget.open)}
        className="rounded-xl border border-slate-200 dark:border-slate-800/80 bg-slate-50/60 dark:bg-dark-950/60"
      >
        <summary className="cursor-pointer px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200 rounded-xl focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
          Nodes as a list: {filteredNodes.length} BGC{filteredNodes.length === 1 ? '' : 's'} in {nodeFamilies.length} famil
          {nodeFamilies.length === 1 ? 'y' : 'ies'}
          {filteredNodes.length < allNodes.length ? ` (filtered from ${allNodes.length})` : ''}
        </summary>
        {listOpen && (
          <div className="px-4 pb-4 space-y-3 max-h-80 overflow-y-auto">
            <p className="text-caption text-slate-700 dark:text-slate-300">
              Choose a BGC to open the same details as a click on its node. The search box and the class filter above
              narrow this list as they narrow the graph.
            </p>
            {nodeFamilies.length === 0 ? (
              <p className="text-xs italic text-slate-600 dark:text-slate-400">No BGC matches the active filters.</p>
            ) : (
              nodeFamilies.map(([gcfId, members]) => (
                <section key={gcfId} aria-label={`Family ${gcfId}`} className="space-y-1.5">
                  <h5 className="text-caption font-bold font-mono text-purple-700 dark:text-purple-300">
                    {gcfId} ({members.length} member{members.length === 1 ? '' : 's'})
                  </h5>
                  <ul className="flex flex-wrap gap-2">
                    {members.map((node) => (
                      <li key={node.id}>
                        <button
                          type="button"
                          onClick={(e) => openDetails(node, e.currentTarget, true)}
                          aria-label={`${node.id}, ${node.cluster_class}, ${node.gcf_id}: show details`}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 text-xs font-mono text-slate-900 dark:text-slate-100 hover:border-purple-500 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        >
                          <span
                            className="w-2.5 h-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: CLASS_COLORS[node.cluster_class] || '#64748b' }}
                            aria-hidden="true"
                          />
                          <span className="[overflow-wrap:anywhere] text-left">{node.id}</span>
                          <span className="font-sans text-caption text-slate-600 dark:text-slate-400">{node.cluster_class}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ))
            )}
          </div>
        )}
      </details>

      {/* COMPREHENSIVE ON-SCREEN LEGEND PANEL */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800/80 bg-slate-50/60 dark:bg-dark-950/60 p-4 space-y-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800/80 pb-2.5">
          <div className="flex items-center gap-2">
            <Compass className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200">
              Network Visual Legend & Annotation Guide
            </h4>
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-mono text-slate-600 dark:text-slate-400">
            <span>
              Total: <strong className="text-slate-900 dark:text-white">{stats.totalBgcs}</strong> BGCs
            </span>
            {bigscape?.status === 'completed' ? (
              <>
                <span>•</span>
                <span>
                  GCFs: <strong className="text-purple-600 dark:text-purple-400">{stats.totalGcfs}</strong> Families
                </span>
                <span>•</span>
                <span>
                  Clustered: <strong className="text-cyan-700 dark:text-cyan-400">{stats.clusteredCount}</strong> ({Math.round((stats.clusteredCount / Math.max(1, stats.totalBgcs)) * 100)}%)
                </span>
                <span>•</span>
                <span>
                  Edges: <strong className="text-slate-900 dark:text-white">{allEdges.length}</strong>
                </span>
              </>
            ) : (
              <>
                <span>•</span>
                <span>
                  BiG-SCAPE: <strong className="text-slate-900 dark:text-white">{bigscapeState.word}</strong> (no family count)
                </span>
              </>
            )}
          </div>
        </div>

        {/* Legend Content Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          {/* Column 1: Biosynthetic Classes */}
          <div className="space-y-1.5">
            <span className="text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
              Biosynthetic Classes (Node Fill)
            </span>
            <div className="flex flex-wrap gap-2">
              {Object.entries(classCounts)
                .sort((a, b) => b[1] - a[1])
                .map(([cls, count]) => {
                  const color = CLASS_COLORS[cls] || '#64748b';
                  const isFiltered = classFilter === cls;
                  return (
                    <button
                      type="button"
                      key={cls}
                      onClick={() => setClassFilter(isFiltered ? 'All' : cls)}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-medium transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                        isFiltered
                          ? 'bg-slate-200 dark:bg-dark-800 border-cyan-700 dark:border-cyan-500 text-slate-900 dark:text-white shadow-sm'
                          : 'bg-white dark:bg-dark-900 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 hover:border-slate-400 dark:hover:border-slate-700'
                      }`}
                      title={`Filter by ${cls}`}
                    >
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                      <span>{cls}</span>
                      <span className="font-mono text-slate-600 dark:text-slate-400 text-caption">({count})</span>
                    </button>
                  );
                })}
            </div>
          </div>

          {/* Column 2: Mobilome & Structural Topology */}
          <div className="space-y-1.5">
            <span className="text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
              Mobilome & Node Structure
            </span>
            <div className="space-y-1.5 text-slate-700 dark:text-slate-300">
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full border-2 border-cyan-700 dark:border-cyan-500 bg-cyan-500/20 inline-block shrink-0" />
                <span>
                  <strong>Selected BGC Node</strong>: active cluster focus
                </span>
              </div>
              <ElementNotComputed what="Starship elements in GCFs" compact />
            </div>
          </div>

          {/* Column 3: BiG-SCAPE distances (metadata.bigscape, T64) */}
          <div className="space-y-1.5">
            <span className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400 block mb-1">
              BiG-SCAPE Distances
            </span>
            <div className="space-y-1.5 text-slate-700 dark:text-slate-300">
              {cutoff !== null ? (
                <>
                  <div className="flex items-center gap-2">
                    <span className="w-6 h-0.5 bg-slate-500 dark:bg-slate-400 inline-block shrink-0" aria-hidden="true" />
                    <span>
                      <strong>Edge</strong>: the smallest BiG-SCAPE distance between the records of two BGCs; BiG-SCAPE keeps pairs with distance &lt; {cutoff} and writes two decimals
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="w-6 inline-block shrink-0 border-t-2 border-dashed border-slate-500 dark:border-slate-400" aria-hidden="true" />
                    <span>
                      <strong>Dashed edge</strong>: the two BGCs carry different GCF IDs
                    </span>
                  </div>
                </>
              ) : (
                <p className="text-slate-600 dark:text-slate-400 italic">
                  {bigscape?.status === 'skipped'
                    ? `No distances: BiG-SCAPE was skipped (${bigscape.reason ?? NO_REASON_RECORDED}).`
                    : `No distances: this dataset carries no BiG-SCAPE run record (${bigscapeWhy}), so families are drawn without edges.`}
                </p>
              )}
              <div className="flex items-center gap-2">
                <span className="w-6 h-1 bg-cyan-600 dark:bg-cyan-400 inline-block shrink-0" aria-hidden="true" />
                <span>
                  <strong>Active Family Network</strong>: edges of the selected or hovered GCF
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="px-1.5 py-0.5 rounded-sm bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-500/30 font-mono text-caption font-bold">
                  FAM_XXXXX
                </span>
                <span>
                  <strong>Cluster Centroid</strong>: BiG-SCAPE Gene Cluster Family
                </span>
              </div>
              {cutoff !== null && familiesWithoutEdge.length > 0 && (
                <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                  {familiesWithoutEdge.length} of {stats.totalGcfs} famil{stats.totalGcfs === 1 ? 'y' : 'ies'}{' '}
                  {familiesWithoutEdge.length === 1 ? 'has' : 'have'} no edge between their consolidated BGCs:{' '}
                  <span className="font-mono">{familiesWithoutEdge.join(', ')}</span>.
                </p>
              )}
              {collapsed.unmapped + collapsed.sameBgc + stats.edgesOffNetwork > 0 && (
                <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                  Not drawn: {collapsed.sameBgc} record pair{collapsed.sameBgc === 1 ? '' : 's'} within one BGC,{' '}
                  {collapsed.unmapped} with an end outside every consolidated BGC, {stats.edgesOffNetwork} BGC pair
                  {stats.edgesOffNetwork === 1 ? '' : 's'} involving a BGC without a GCF ID.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* The reference instance of the figure, while the export reads it (T202): off screen, never in a frame */}
      <ReferenceHost active={reference.active}>{referenceFrame && renderSvg(referenceFrame, 'reference')}</ReferenceHost>
    </div>
  );
};
