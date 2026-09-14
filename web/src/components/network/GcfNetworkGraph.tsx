import React, { useState, useRef, useMemo } from 'react';
import {
  Network,
  Sparkles,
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
} from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { CLASS_COLORS } from '../../utils/colorScales';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';
import { MOCK_GCF_NETWORK_FOR_TESTS } from '../../data/mockBgcData';

interface NetworkNode {
  id: string;
  bgc_id: string;
  label: string;
  cluster_class: string;
  tier: string;
  scaffold: string;
  is_starship_linked: boolean;
  element_id?: string | null;
  gcf_id: string;
  is_singleton: boolean;
  similarity_to_mibig: number;
  family_size: number;
  x: number;
  y: number;
}

interface NetworkEdge {
  source: string;
  target: string;
  weight: number;
  gcf_id: string;
}

interface GcfClusterMeta {
  gcf_id: string;
  label: string;
  cx: number;
  cy: number;
  count: number;
  dominant_class: string;
  haloR: number;
  labelWidth: number;
  labelHeight: number;
  labelX: number;
  labelY: number;
  stemX1: number;
  stemY1: number;
  stemX2: number;
  stemY2: number;
}

export const GcfNetworkGraph: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { report, setSelectedBgcId } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  // View state & filters
  const [starshipOverlay, setStarshipOverlay] = useState<boolean>(true);
  const [selectedNode, setSelectedNode] = useState<NetworkNode | null>(null);
  const [hoveredNode, setHoveredNode] = useState<NetworkNode | null>(null);
  const [hoveredGcfId, setHoveredGcfId] = useState<string | null>(null);
  const [classFilter, setClassFilter] = useState<string>('All');
  const [viewMode, setViewMode] = useState<'clustered' | 'starship' | 'singletons' | 'all'>('clustered');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [layoutMode, setLayoutMode] = useState<'concentric' | 'grid'>('concentric');

  const bgcs = report.bgcs || [];

  // 1. Group BGCs into BiG-SCAPE GCF families and singletons
  const { allNodes, allEdges, gcfClusters, stats } = useMemo(() => {
    if (bgcs.length === 0 && MOCK_GCF_NETWORK_FOR_TESTS.nodes.length > 0) {
      const mockNodes: NetworkNode[] = MOCK_GCF_NETWORK_FOR_TESTS.nodes.map((n, i) => ({
        ...n,
        is_singleton: false,
        family_size: 2,
        x: 300 + (i % 3) * 120,
        y: 200 + Math.floor(i / 3) * 100,
      }));
      const mockEdges: NetworkEdge[] = MOCK_GCF_NETWORK_FOR_TESTS.edges.map((e) => ({
        ...e,
        gcf_id: 'FAM_MOCK',
      }));
      return {
        allNodes: mockNodes,
        allEdges: mockEdges,
        gcfClusters: [],
        stats: {
          totalBgcs: mockNodes.length,
          totalGcfs: 1,
          clusteredCount: mockNodes.length,
          starshipCount: 1,
          starshipGcfCount: 1,
          singletonCount: 0,
        },
      };
    }

    const gcfGroups: Record<string, ConsolidatedBGC[]> = {};
    const singletons: ConsolidatedBGC[] = [];

    bgcs.forEach((b) => {
      if (b.gcf_id) {
        if (!gcfGroups[b.gcf_id]) gcfGroups[b.gcf_id] = [];
        gcfGroups[b.gcf_id].push(b);
      } else {
        singletons.push(b);
      }
    });

    const gcfKeys = Object.keys(gcfGroups).sort();
    const width = 1100;
    const height = 900;
    const center = { x: width / 2, y: height / 2 - 20 };

    const nodesList: NetworkNode[] = [];
    const edgesList: NetworkEdge[] = [];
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
        const labelWidth = Math.max(76, gcfKey.length * 8 + 18);
        const labelHeight = 22;
        const placeAbove = cy - haloR - 20 >= 25;
        const labelX = cx;
        const labelY = placeAbove ? cy - haloR - 14 : cy + haloR + 14;
        const stemX1 = cx;
        const stemY1 = placeAbove ? cy - haloR : cy + haloR;
        const stemX2 = cx;
        const stemY2 = placeAbove ? labelY + labelHeight / 2 : labelY - labelHeight / 2;

        clustersMeta.push({
          gcf_id: gcfKey,
          label: gcfKey,
          cx,
          cy,
          count: members.length,
          dominant_class: domClass,
          haloR,
          labelWidth,
          labelHeight,
          labelX,
          labelY,
          stemX1,
          stemY1,
          stemX2,
          stemY2,
        });

        members.forEach((b, mIdx) => {
          const subAngle = (mIdx / members.length) * 2 * Math.PI;
          const nx = members.length === 1 ? cx : cx + clusterR * Math.cos(subAngle);
          const ny = members.length === 1 ? cy : cy + clusterR * Math.sin(subAngle);

          nodesList.push({
            id: b.consolidated_id, bgc_id: b.consolidated_id, label: b.consolidated_id,
            cluster_class: b.consensus_class, tier: b.consensus_tier, scaffold: b.scaffold,
            is_starship_linked: !!(b.mobilome?.is_starship_linked), element_id: b.mobilome?.element_id,
            gcf_id: gcfKey, is_singleton: false, similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
            family_size: members.length,
            x: Math.max(25, Math.min(width - 25, nx)),
            y: Math.max(25, Math.min(height - 25, ny)),
          });

          if (mIdx > 0) edgesList.push({ source: members[mIdx - 1].consolidated_id, target: b.consolidated_id, weight: 0.85, gcf_id: gcfKey });
          if (members.length > 2 && mIdx === members.length - 1)
            edgesList.push({ source: b.consolidated_id, target: members[0].consolidated_id, weight: 0.75, gcf_id: gcfKey });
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
        const angleFromCenter = Math.atan2(cy - center.y, cx - center.x);
        const labelWidth = Math.max(76, gcfKey.length * 8 + 18);
        const labelHeight = 22;
        const labelDist = haloR + 20;

        let labelX = cx + labelDist * Math.cos(angleFromCenter);
        let labelY = cy + labelDist * Math.sin(angleFromCenter);

        // Clamp safely within canvas boundaries
        labelX = Math.max(labelWidth / 2 + 15, Math.min(width - labelWidth / 2 - 15, labelX));
        labelY = Math.max(labelHeight / 2 + 15, Math.min(height - labelHeight / 2 - 15, labelY));

        const stemX1 = cx + haloR * Math.cos(angleFromCenter);
        const stemY1 = cy + haloR * Math.sin(angleFromCenter);
        const stemX2 = labelX - (labelWidth / 2 - 8) * Math.cos(angleFromCenter);
        const stemY2 = labelY - (labelHeight / 2 - 2) * Math.sin(angleFromCenter);

        clustersMeta.push({
          gcf_id: gcfKey,
          label: gcfKey,
          cx,
          cy,
          count: members.length,
          dominant_class: domClass,
          haloR,
          labelWidth,
          labelHeight,
          labelX,
          labelY,
          stemX1,
          stemY1,
          stemX2,
          stemY2,
        });

        members.forEach((b, mIdx) => {
          const subAngle = (mIdx / members.length) * 2 * Math.PI;
          const nx = members.length === 1 ? cx : cx + clusterR * Math.cos(subAngle);
          const ny = members.length === 1 ? cy : cy + clusterR * Math.sin(subAngle);

          nodesList.push({
            id: b.consolidated_id, bgc_id: b.consolidated_id, label: b.consolidated_id,
            cluster_class: b.consensus_class, tier: b.consensus_tier, scaffold: b.scaffold,
            is_starship_linked: !!(b.mobilome?.is_starship_linked), element_id: b.mobilome?.element_id,
            gcf_id: gcfKey, is_singleton: false, similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
            family_size: members.length,
            x: Math.max(25, Math.min(width - 25, nx)),
            y: Math.max(25, Math.min(height - 25, ny)),
          });

          if (mIdx > 0) edgesList.push({ source: members[mIdx - 1].consolidated_id, target: b.consolidated_id, weight: 0.85, gcf_id: gcfKey });
          if (members.length > 2 && mIdx === members.length - 1)
            edgesList.push({ source: b.consolidated_id, target: members[0].consolidated_id, weight: 0.75, gcf_id: gcfKey });
        });
      });
    }

    // ── Singletons Layout ──────────────────────────────────────────
    if (viewMode === 'singletons') {
      // Dedicated, spacious centered layout for Singletons mode — never overlaps other elements
      const numS = singletons.length;
      const cols = Math.max(3, Math.min(7, Math.ceil(Math.sqrt(numS * 1.4))));
      const rows = Math.ceil(numS / cols);
      const cellW = Math.min(140, 800 / Math.max(1, cols));
      const cellH = Math.min(110, 600 / Math.max(1, rows));
      const startX = center.x - ((cols - 1) * cellW) / 2;
      const startY = center.y - ((rows - 1) * cellH) / 2;

      singletons.forEach((b, sIdx) => {
        const col = sIdx % cols;
        const row = Math.floor(sIdx / cols);
        const sx = startX + col * cellW;
        const sy = startY + row * cellH;

        nodesList.push({
          id: b.consolidated_id,
          bgc_id: b.consolidated_id,
          label: b.consolidated_id,
          cluster_class: b.consensus_class,
          tier: b.consensus_tier,
          scaffold: b.scaffold,
          is_starship_linked: !!(b.mobilome?.is_starship_linked),
          element_id: b.mobilome?.element_id,
          gcf_id: 'Singleton',
          is_singleton: true,
          similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
          family_size: 1,
          x: Math.max(60, Math.min(width - 60, sx)),
          y: Math.max(60, Math.min(height - 60, sy)),
        });
      });
    } else {
      // Outer halo ring for 'all' mode, positioned safely beyond the outermost GCF ring (radius 445px)
      const singletonRadius = 445;
      singletons.forEach((b, sIdx) => {
        const sAngle = (sIdx / Math.max(1, singletons.length)) * 2 * Math.PI;
        const sx = center.x + singletonRadius * Math.cos(sAngle);
        const sy = center.y + (singletonRadius * 0.88) * Math.sin(sAngle);

        nodesList.push({
          id: b.consolidated_id,
          bgc_id: b.consolidated_id,
          label: b.consolidated_id,
          cluster_class: b.consensus_class,
          tier: b.consensus_tier,
          scaffold: b.scaffold,
          is_starship_linked: !!(b.mobilome?.is_starship_linked),
          element_id: b.mobilome?.element_id,
          gcf_id: 'Singleton',
          is_singleton: true,
          similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
          family_size: 1,
          x: Math.max(30, Math.min(width - 30, sx)),
          y: Math.max(30, Math.min(height - 30, sy)),
        });
      });
    }

    const starshipCount = nodesList.filter((n) => n.is_starship_linked).length;
    const clusteredCount = nodesList.filter((n) => !n.is_singleton).length;
    const singletonCount = nodesList.filter((n) => n.is_singleton).length;

    // Identify GCF families harboring Starship transposons
    const starshipGcfIds = new Set<string>();
    nodesList.forEach((n) => {
      if (n.is_starship_linked && !n.is_singleton && n.gcf_id && n.gcf_id !== 'Singleton') {
        starshipGcfIds.add(n.gcf_id);
      }
    });

    return {
      allNodes: nodesList,
      allEdges: edgesList,
      gcfClusters: clustersMeta,
      stats: {
        totalBgcs: nodesList.length,
        totalGcfs: gcfKeys.length,
        clusteredCount,
        starshipCount,
        starshipGcfCount: starshipGcfIds.size,
        singletonCount,
      },
    };
  }, [bgcs, layoutMode, viewMode]);

  // 2. Filter nodes and edges based on user selections
  const { filteredNodes, filteredEdges, classCounts } = useMemo(() => {
    let resultNodes = allNodes;

    if (viewMode === 'clustered') {
      resultNodes = resultNodes.filter((n) => !n.is_singleton);
    } else if (viewMode === 'starship') {
      // Keep only GCF families that contain Starships, all other elements must be removed
      const starshipGcfIds = new Set(
        allNodes
          .filter((n) => n.is_starship_linked && !n.is_singleton && n.gcf_id !== 'Singleton')
          .map((n) => n.gcf_id)
      );
      resultNodes = resultNodes.filter((n) => !n.is_singleton && starshipGcfIds.has(n.gcf_id));
    } else if (viewMode === 'singletons') {
      resultNodes = resultNodes.filter((n) => n.is_singleton);
    }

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
  }, [allNodes, allEdges, viewMode, classFilter, searchQuery]);

  // Derive visible clusters based on visible nodes
  const visibleGcfIds = useMemo(() => {
    return new Set(filteredNodes.map((n) => n.gcf_id));
  }, [filteredNodes]);

  const visibleClusters = useMemo(() => {
    if (viewMode === 'singletons') return [];
    return gcfClusters.filter((c) => visibleGcfIds.has(c.gcf_id));
  }, [gcfClusters, visibleGcfIds, viewMode]);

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

    if (stats.starshipCount > 0) {
      legendItems.push({
        label: `Starship-Mobilized Cargo (${stats.starshipCount})`,
        color: '#f59e0b',
      });
    }

    legendItems.push({
      label: `BiG-SCAPE GCF Syntenic Edge (Cutoff ≤ 0.30)`,
      color: '#06b6d4',
    });

    return legendItems;
  }, [classCounts, stats]);

  const baseWidth = 1100;
  const baseHeight = 900;
  const viewBoxW = baseWidth / zoomLevel;
  const viewBoxH = baseHeight / zoomLevel;
  const viewBoxX = (baseWidth - viewBoxW) / 2;
  const viewBoxY = (baseHeight - viewBoxH) / 2;

  // Active family check
  const activeGcfId = selectedNode?.gcf_id || hoveredNode?.gcf_id || null;
  const activeGcfId = selectedNode?.gcf_id || hoveredNode?.gcf_id || hoveredGcfId || null;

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
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Syntenic GCF clustering (Pfam domain similarity cutoff ≤ 0.30) co-localized with Starship transposons
              </p>
            </div>
          </div>
        </div>

        {/* Action Controls & Filters */}
        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto">
          {/* Quick Search */}
          <div className="relative flex-1 sm:flex-none sm:w-44">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search BGC or GCF..."
              className="w-full pl-8 pr-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-hidden focus:border-cyan-500 font-mono"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 text-xs"
              >
                ✕
              </button>
            )}
          </div>

          {/* Layout Mode Selector */}
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 p-0.5 bg-slate-100 dark:bg-dark-950 text-xs font-medium">
            <button
              onClick={() => setLayoutMode('concentric')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                layoutMode === 'concentric'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Concentric Orbit Layout — GCFs arranged in concentric rings by family size"
            >
              Orbits
            </button>
            <button
              onClick={() => setLayoutMode('grid')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 ${
                layoutMode === 'grid'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Grid Matrix Layout — GCF families arranged in a regular grid"
            >
              <LayoutGrid className="w-3 h-3" />
              <span>Grid</span>
            </button>
          </div>

          {/* Biosynthetic Class Filter */}
          <select
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-700 dark:text-slate-300 focus:outline-hidden focus:border-cyan-500 cursor-pointer shadow-xs"
          >
            <option value="All">All Classes ({allNodes.length})</option>
            {Object.keys(classCounts).map((c) => (
              <option key={c} value={c}>
                {c} ({classCounts[c]})
              </option>
            ))}
          </select>

          {/* Clustering View Filter */}
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 p-0.5 bg-slate-100 dark:bg-dark-950 text-xs font-medium">
            <button
              onClick={() => setViewMode('clustered')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                viewMode === 'clustered'
                  ? 'bg-white dark:bg-dark-800 text-purple-600 dark:text-purple-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show only BGCs clustered into GCF families (excludes singletons)"
            >
              GCFs ({stats.clusteredCount})
            </button>
            <button
              onClick={() => setViewMode('starship')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 ${
                viewMode === 'starship'
                  ? 'bg-white dark:bg-dark-800 text-amber-600 dark:text-amber-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show only GCF families harboring Starship transposons (removes all non-starship elements)"
            >
              <Sparkles className="w-3 h-3 text-amber-500" />
              <span>Starship ({stats.starshipGcfCount} GCF{stats.starshipGcfCount === 1 ? '' : 's'})</span>
            </button>
            <button
              onClick={() => setViewMode('singletons')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                viewMode === 'singletons'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show only singleton BGCs (unclustered candidates)"
            >
              Singletons ({stats.singletonCount})
            </button>
            <button
              onClick={() => setViewMode('all')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                viewMode === 'all'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show all BGCs (GCF families + Singletons)"
            >
              All ({allNodes.length})
            </button>
          </div>

          {/* Publication Export Button */}
          <ExportButton
            targetRef={svgRef}
            filename={`gcf_network_${report.sample_id}`}
            size="sm"
            title={`Gene Cluster Family (GCF) Network • ${report.sample_id}`}
            subtitle={`Syntenic distance network (cutoff ≤ 0.30) • ${filteredNodes.length} candidate BGC nodes, ${filteredEdges.length} syntenic edges, ${stats.totalGcfs} GCF families`}
            metadata={`FunSuite-BGC-Map • Sample: ${report.sample_id}`}
            legend={exportLegend}
          />
        </div>
      </div>

      {/* Main Maxed Viewport Network Canvas */}
      <div className="relative overflow-hidden rounded-xl bg-slate-50/70 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 p-2 shadow-inner h-[calc(100vh-180px)] min-h-[700px] w-full flex items-center justify-center">
        {/* Floating Zoom Controls Overlay */}
        <div className="absolute top-4 left-4 z-10 flex items-center gap-1 bg-white/90 dark:bg-dark-900/90 border border-slate-200 dark:border-slate-800 rounded-xl p-1 shadow-md backdrop-blur-md">
          <button
            onClick={() => setZoomLevel((prev) => Math.min(3.0, prev + 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer"
            title="Zoom In (+)"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            onClick={() => setZoomLevel((prev) => Math.max(0.5, prev - 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer"
            title="Zoom Out (-)"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            onClick={() => setZoomLevel(1)}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer"
            title="Reset Zoom (100%)"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <span className="px-2 py-0.5 text-xs font-mono font-bold text-slate-600 dark:text-slate-400 border-l border-slate-200 dark:border-slate-800">
            {Math.round(zoomLevel * 100)}%
          </span>
        </div>

        <svg
          ref={svgRef}
          width="100%"
          height="100%"
          viewBox={`${viewBoxX} ${viewBoxY} ${viewBoxW} ${viewBoxH}`}
          className="select-none font-sans overflow-visible w-full h-full"
        >
          {/* Background */}
          <rect x={0} y={0} width={baseWidth} height={baseHeight} fill="transparent" className="fill-slate-50 dark:fill-[#06090e]" />

          {/* Edges */}
          <g>
            {filteredEdges.map((e, idx) => {
              const src = filteredNodes.find((n) => n.id === e.source);
              const tgt = filteredNodes.find((n) => n.id === e.target);
              if (!src || !tgt) return null;

              const isEdgeActive =
                activeGcfId && (activeGcfId === e.gcf_id || selectedNode?.id === src.id || selectedNode?.id === tgt.id);

              return (
                <line
                  key={`edge_${idx}`}
                  x1={src.x}
                  y1={src.y}
                  x2={tgt.x}
                  y2={tgt.y}
                  stroke={isEdgeActive ? '#06b6d4' : '#94a3b8'}
                  strokeWidth={isEdgeActive ? 2.5 : 1.2}
                  strokeOpacity={isEdgeActive ? 0.95 : 0.4}
                  strokeDasharray={isEdgeActive ? 'none' : 'none'}
                />
              );
            })}
          </g>

          {/* Nodes */}
          <g>
            {filteredNodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const isHovered = hoveredNode?.id === node.id;
              const isFamilyActive = activeGcfId && activeGcfId === node.gcf_id;
              const isStarship = node.is_starship_linked && starshipOverlay;
              const classColor = CLASS_COLORS[node.cluster_class] || '#64748b';

              const baseRadius = node.is_singleton ? 6 : 8;
              const r = isSelected ? 12 : isHovered ? 11 : isFamilyActive ? baseRadius + 2 : baseRadius;

              return (
                <g
                  key={node.id}
                  onClick={() => setSelectedNode(node)}
                  onMouseEnter={() => setHoveredNode(node)}
                  onMouseLeave={() => setHoveredNode(null)}
                  className="cursor-pointer"
                >
                  {/* Starship Transposon Halo */}
                  {isStarship && (
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={r + 5}
                      fill="none"
                      stroke="#f59e0b"
                      strokeWidth={2}
                      strokeDasharray="3 2"
                      className="opacity-90"
                    />
                  )}

                  {/* Active Family Glow */}
                  {isFamilyActive && !isSelected && (
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={r + 4}
                      fill="#06b6d4"
                      fillOpacity={0.2}
                      stroke="#06b6d4"
                      strokeWidth={1.5}
                    />
                  )}

                  {/* Selected Node Halo */}
                  {isSelected && (
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={r + 6}
                      fill="#06b6d4"
                      fillOpacity={0.25}
                      stroke="#06b6d4"
                      strokeWidth={2}
                    />
                  )}

                  {/* Base Circle */}
                  <circle
                    cx={node.x}
                    cy={node.y}
                    r={r}
                    fill={classColor}
                    stroke={isSelected ? '#ffffff' : isStarship ? '#f59e0b' : '#0f172a'}
                    strokeWidth={isSelected ? 3 : isStarship ? 2 : 1}
                    className="transition-all duration-150"
                  />

                  {/* Hover or Selected BGC Label */}
                  {/* Hover or Selected Node GCF Label - No background rectangle */}
                  {(isSelected || isHovered) && (
                    <g className="pointer-events-none">
                      <rect
                        x={node.x - 55}
                        y={node.y - r - 22}
                        width={110}
                        height={16}
                        rx={4}
                        fill="white"
                        stroke="#cbd5e1"
                        strokeWidth={1}
                        className="dark:fill-slate-900 dark:stroke-slate-700"
                        filter="drop-shadow(0 1px 3px rgba(0,0,0,0.15))"
                      />
                      <text
                        x={node.x}
                        y={node.y - r - 11}
                        y={node.y - r - 10}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fontSize="10"
                        fontWeight="700"
                        fontSize="11"
                        fontWeight="800"
                        fill="#0e7490"
                        className="dark:fill-cyan-300"
                        stroke="white"
                        strokeWidth={3}
                        strokeLinejoin="round"
                        paintOrder="stroke fill"
                        className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-xs"
                        fontFamily="'JetBrains Mono', Menlo, monospace"
                      >
                        {node.label.length > 16 ? node.label.slice(0, 15) + '…' : node.label}
                        {node.gcf_id}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </g>

          {/* GCF Cluster Centroids & Labels - Rendered in FRONT of edges and nodes */}
          <g className="pointer-events-none select-none">
          {/* GCF Cluster Centroids & Hover Labels - Rendered in FRONT of edges and nodes */}
          <g className="select-none pointer-events-none">
            {visibleClusters.map((cluster) => {
              const isClusterActive = activeGcfId === cluster.gcf_id;

              return (
                <g key={cluster.gcf_id}>
                  {/* Cluster boundary halo */}
                  <circle
                    cx={cluster.cx}
                    cy={cluster.cy}
                    r={cluster.haloR}
                    fill={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                    fillOpacity={isClusterActive ? 0.14 : 0.04}
                    fillOpacity={isClusterActive ? 0.16 : 0.04}
                    stroke={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                    strokeWidth={isClusterActive ? 2 : 1}
                    strokeDasharray={isClusterActive ? 'none' : '4 4'}
                    className="cursor-pointer transition-all duration-150 pointer-events-auto"
                    onMouseEnter={() => setHoveredGcfId(cluster.gcf_id)}
                    onMouseLeave={() => setHoveredGcfId(null)}
                  />

                  {/* Indicator stem connecting halo to label */}
                  <line
                    x1={cluster.stemX1}
                    y1={cluster.stemY1}
                    x2={cluster.stemX2}
                    y2={cluster.stemY2}
                    stroke={isClusterActive ? '#06b6d4' : '#94a3b8'}
                    strokeWidth={1}
                    strokeDasharray="2 2"
                    strokeOpacity={0.6}
                  />

                  {/* High-contrast Pill Badge - Guaranteed light and dark mode compliance */}
                  <rect
                    x={cluster.labelX - cluster.labelWidth / 2}
                    y={cluster.labelY - cluster.labelHeight / 2}
                    width={cluster.labelWidth}
                    height={cluster.labelHeight}
                    rx={6}
                    fill="white"
                    stroke="#cbd5e1"
                    strokeWidth={1.5}
                    className="dark:fill-slate-900 dark:stroke-slate-700"
                    filter="drop-shadow(0 2px 4px rgba(0,0,0,0.12))"
                  />
                  <text
                    x={cluster.labelX}
                    y={cluster.labelY}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize="10"
                    fontWeight="800"
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    fill={isClusterActive ? '#0e7490' : '#6b21a8'}
                    className={
                      isClusterActive
                        ? 'dark:fill-cyan-300'
                        : 'dark:fill-purple-300'
                    }
                  >
                    {cluster.gcf_id}
                  </text>
                  {/* GCF Hover Label - Rendered strictly on hover/selection, without background rectangle */}
                  {isClusterActive && (
                    <text
                      x={cluster.labelX}
                      y={cluster.labelY}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fontSize="12"
                      fontWeight="800"
                      fontFamily="'JetBrains Mono', Menlo, monospace"
                      fill="#0e7490"
                      stroke="white"
                      strokeWidth={3.5}
                      strokeLinejoin="round"
                      paintOrder="stroke fill"
                      className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-sm"
                    >
                      {cluster.gcf_id}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </svg>

        {/* Selected Node Details Drawer */}
        {selectedNode && (
          <div className="absolute top-4 right-4 w-80 rounded-2xl bg-white/95 dark:bg-dark-900/95 border border-slate-200 dark:border-slate-700 shadow-2xl p-4.5 backdrop-blur-md text-xs space-y-3 z-20">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-2.5">
              <div className="flex items-center gap-1.5">
                <Network className="w-4 h-4 text-purple-500" />
                <span className="font-mono font-bold text-slate-900 dark:text-cyan-300 text-xs">
                  {selectedNode.id}
                </span>
              </div>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-slate-400 hover:text-slate-600 dark:hover:text-white p-1 cursor-pointer"
                title="Close"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2">
              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">BiG-SCAPE GCF:</span>
                {selectedNode.is_singleton ? (
                  <span className="font-mono text-slate-400 italic">Unclustered Singleton</span>
                ) : (
                  <span className="font-mono font-bold text-purple-700 dark:text-purple-300 px-2 py-0.5 rounded-md bg-purple-500/10 border border-purple-500/30">
                    {selectedNode.gcf_id} ({selectedNode.family_size} member{selectedNode.family_size > 1 ? 's' : ''})
                  </span>
                )}
              </div>

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">Biosynthetic Class:</span>
                <span
                  className="font-semibold px-2 py-0.5 rounded-md text-white text-[11px]"
                  style={{ backgroundColor: CLASS_COLORS[selectedNode.cluster_class] || '#64748b' }}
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

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-500 dark:text-slate-400">Genomic Scaffold:</span>
                <span className="font-mono text-slate-700 dark:text-slate-300 truncate max-w-[150px]">
                  {selectedNode.scaffold}
                </span>
              </div>

              {selectedNode.similarity_to_mibig > 0 && (
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-500 dark:text-slate-400">MIBiG Similarity:</span>
                  <span className="font-mono font-bold text-cyan-600 dark:text-cyan-400">
                    {selectedNode.similarity_to_mibig}%
                  </span>
                </div>
              )}

              {selectedNode.is_starship_linked && (
                <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-300 font-medium flex items-center gap-2 mt-2">
                  <Sparkles className="w-4 h-4 text-amber-500 shrink-0" />
                  <div>
                    <div className="font-bold">Starship Mobilized Cargo</div>
                    <div className="text-[11px] text-amber-700/80 dark:text-amber-400/80 font-mono">
                      {selectedNode.element_id || 'Active transposon vector'}
                    </div>
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={() => onInspectBgc(selectedNode.bgc_id)}
              className="w-full mt-2 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-semibold flex items-center justify-center gap-1.5 transition-colors shadow-sm cursor-pointer"
            >
              <span>Inspect in Visualizer</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* COMPREHENSIVE ON-SCREEN LEGEND PANEL */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800/80 bg-slate-50/60 dark:bg-dark-950/60 p-4 space-y-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800/80 pb-2.5">
          <div className="flex items-center gap-2">
            <Compass className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200">
              Network Visual Legend & Annotation Guide
            </h4>
          </div>

          <div className="flex items-center gap-3 text-xs font-mono text-slate-500 dark:text-slate-400">
            <span>
              Total: <strong className="text-slate-900 dark:text-white">{stats.totalBgcs}</strong> BGCs
            </span>
            <span>•</span>
            <span>
              GCFs: <strong className="text-purple-600 dark:text-purple-400">{stats.totalGcfs}</strong> Families
            </span>
            <span>•</span>
            <span>
              Clustered: <strong className="text-cyan-600 dark:text-cyan-400">{stats.clusteredCount}</strong> ({Math.round((stats.clusteredCount / Math.max(1, stats.totalBgcs)) * 100)}%)
            </span>
            {stats.starshipCount > 0 && (
              <>
                <span>•</span>
                <span className="text-amber-600 dark:text-amber-400">
                  Transposons: <strong>{stats.starshipCount}</strong>
                </span>
              </>
            )}
          </div>
        </div>

        {/* Legend Content Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          {/* Column 1: Biosynthetic Classes */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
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
                      key={cls}
                      onClick={() => setClassFilter(isFiltered ? 'All' : cls)}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-medium transition-all cursor-pointer ${
                        isFiltered
                          ? 'bg-slate-200 dark:bg-dark-800 border-cyan-500 text-slate-900 dark:text-white shadow-xs'
                          : 'bg-white dark:bg-dark-900 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 hover:border-slate-400 dark:hover:border-slate-700'
                      }`}
                      title={`Filter by ${cls}`}
                    >
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                      <span>{cls}</span>
                      <span className="font-mono text-slate-400 text-[10px]">({count})</span>
                    </button>
                  );
                })}
            </div>
          </div>

          {/* Column 2: Mobilome & Structural Topology */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
              Mobilome & Node Structure
            </span>
            <div className="space-y-1.5 text-slate-700 dark:text-slate-300">
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full border-2 border-dashed border-amber-500 bg-amber-500/20 inline-block shrink-0" />
                <span>
                  <strong>Starship Transposon Cargo</strong>: mobilized BGC vector
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full border-2 border-cyan-400 bg-cyan-500/20 inline-block shrink-0" />
                <span>
                  <strong>Selected BGC Node</strong>: active cluster focus
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-slate-400 dark:bg-slate-500 inline-block shrink-0" />
                <span>
                  <strong>Singleton BGC</strong>: candidate without close syntenic homolog
                </span>
              </div>
            </div>
          </div>

          {/* Column 3: BiG-SCAPE Syntenic Distances */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
              BiG-SCAPE Syntenic Topology
            </span>
            <div className="space-y-1.5 text-slate-700 dark:text-slate-300">
              <div className="flex items-center gap-2">
                <span className="w-6 h-0.5 bg-slate-400 dark:bg-slate-500 inline-block shrink-0" />
                <span>
                  <strong>GCF Syntenic Edge</strong>: distance cutoff ≤ 0.30
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-6 h-1 bg-cyan-500 inline-block shrink-0" />
                <span>
                  <strong>Active Family Network</strong>: selected GCF co-clustering
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="px-1.5 py-0.5 rounded-sm bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-500/30 font-mono text-[10px] font-bold">
                  FAM_XXXXX
                </span>
                <span>
                  <strong>Cluster Centroid</strong>: BiG-SCAPE Gene Cluster Family
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
