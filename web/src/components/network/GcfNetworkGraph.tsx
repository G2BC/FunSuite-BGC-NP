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
  Loader2,
} from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { CLASS_COLORS } from '../../utils/colorScales';
import { mibigHitScore } from '../../utils/mibigScore';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';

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
  similarity_to_mibig: number;
  mibig_compound?: string | null;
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

export const GcfNetworkGraph: React.FC<{
  onInspectBgc: (id: string) => void;
  navigate?: (route: string) => void;
}> = ({ onInspectBgc, navigate }) => {
  const { report, setSelectedBgcId, isLoading, availableSamples, loadSampleById } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  // View state & filters
  const [starshipOverlay, setStarshipOverlay] = useState<boolean>(true);
  const [selectedNode, setSelectedNode] = useState<NetworkNode | null>(null);
  const [hoveredNode, setHoveredNode] = useState<NetworkNode | null>(null);
  const [hoveredGcfId, setHoveredGcfId] = useState<string | null>(null);
  const [classFilter, setClassFilter] = useState<string>('All');
  const [viewMode, setViewMode] = useState<'all' | 'starship'>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [layoutMode, setLayoutMode] = useState<'concentric' | 'grid'>('concentric');

  const bgcs = report.bgcs || [];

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
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-black text-sm shadow-lg shadow-purple-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-purple-500 focus-visible:outline-hidden"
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
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-purple-500 hover:bg-purple-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-xs focus-visible:ring-2 focus-visible:ring-purple-500 focus-visible:outline-hidden"
                >
                  <span className="text-purple-600 dark:text-purple-400">{s.id}</span>
                  {s.organism && (
                    <span className="font-sans font-normal text-slate-600 dark:text-slate-400">
                      ({s.organism})
                    </span>
                  )}
                  <span className="text-purple-600 dark:text-purple-400 font-bold">&rarr;</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  // 1. Group BGCs into BiG-SCAPE GCF families (singletons excluded from network)
  const { allNodes, allEdges, gcfClusters, stats } = useMemo(() => {
    if (bgcs.length === 0) {
      return {
        allNodes: [],
        allEdges: [],
        gcfClusters: [],
        stats: {
          totalBgcs: 0,
          totalGcfs: 0,
          clusteredCount: 0,
          starshipCount: 0,
          starshipGcfCount: 0,
        },
      };
    }

    const gcfGroups: Record<string, ConsolidatedBGC[]> = {};

    bgcs.forEach((b) => {
      if (b.gcf_id && b.gcf_id !== 'Singleton') {
        if (!gcfGroups[b.gcf_id]) gcfGroups[b.gcf_id] = [];
        gcfGroups[b.gcf_id].push(b);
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
            gcf_id: gcfKey, similarity_to_mibig: mibigHitScore(b.mibig_top_hit) ?? 0,
            mibig_compound: b.mibig_top_hit?.compound || b.mibig_top_hit?.description || null,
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
            gcf_id: gcfKey, similarity_to_mibig: mibigHitScore(b.mibig_top_hit) ?? 0,
            mibig_compound: b.mibig_top_hit?.compound || b.mibig_top_hit?.description || null,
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

    const starshipCount = nodesList.filter((n) => n.is_starship_linked).length;
    const clusteredCount = nodesList.length;

    // Identify GCF families harboring Starship transposons
    const starshipGcfIds = new Set<string>();
    nodesList.forEach((n) => {
      if (n.is_starship_linked && n.gcf_id) {
        starshipGcfIds.add(n.gcf_id);
      }
    });

    return {
      allNodes: nodesList,
      allEdges: edgesList,
      gcfClusters: clustersMeta,
      stats: {
        totalBgcs: bgcs.length,
        totalGcfs: gcfKeys.length,
        clusteredCount,
        starshipCount,
        starshipGcfCount: starshipGcfIds.size,
      },
    };
  }, [bgcs, layoutMode]);

  // 2. Filter nodes and edges based on user selections
  const { filteredNodes, filteredEdges, classCounts } = useMemo(() => {
    let resultNodes = allNodes;

    if (viewMode === 'starship') {
      const starshipGcfIds = new Set(
        allNodes
          .filter((n) => n.is_starship_linked && n.gcf_id)
          .map((n) => n.gcf_id)
      );
      resultNodes = resultNodes.filter((n) => starshipGcfIds.has(n.gcf_id));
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
            <Search className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search BGC or GCF..."
              aria-label="Search BGC or GCF"
              className="w-full pl-8 pr-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-hidden focus:border-cyan-500 font-mono"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200 text-xs cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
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
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500 ${
                layoutMode === 'concentric'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Concentric Orbit Layout — GCFs arranged in concentric rings by family size"
              aria-label="Concentric orbit layout"
            >
              Orbits
            </button>
            <button
              type="button"
              onClick={() => setLayoutMode('grid')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500 ${
                layoutMode === 'grid'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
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
            className="px-2.5 py-1.5 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700 rounded-lg text-xs font-semibold text-slate-700 dark:text-slate-300 focus:outline-hidden focus:border-cyan-500 cursor-pointer shadow-xs"
          >
            <option value="All">All Classes ({allNodes.length})</option>
            {Object.keys(classCounts).map((c) => (
              <option key={c} value={c}>
                {c} ({classCounts[c]})
              </option>
            ))}
          </select>

          {/* GCF View Filter */}
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 p-0.5 bg-slate-100 dark:bg-dark-950 text-xs font-medium">
            <button
              type="button"
              onClick={() => setViewMode('all')}
              className={`px-3 py-1 rounded-md transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-purple-500 ${
                viewMode === 'all'
                  ? 'bg-white dark:bg-dark-800 text-purple-600 dark:text-purple-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show all GCF families"
              aria-label="Show all GCF families"
            >
              All GCFs ({stats.totalGcfs})
            </button>
            <button
              type="button"
              onClick={() => setViewMode('starship')}
              className={`px-3 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-amber-500 ${
                viewMode === 'starship'
                  ? 'bg-white dark:bg-dark-800 text-amber-600 dark:text-amber-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Show only GCF families harboring Starship transposons"
              aria-label="Show only GCF families harboring Starship transposons"
            >
              <Sparkles className="w-3 h-3 text-amber-500" />
              <span>Starship ({stats.starshipGcfCount} GCF{stats.starshipGcfCount === 1 ? '' : 's'})</span>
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
        {allNodes.length === 0 ? (
          <div className="text-center p-8 max-w-md mx-auto space-y-4">
            <div className="w-16 h-16 rounded-2xl bg-purple-500/10 dark:bg-purple-500/20 border border-purple-500/30 text-purple-600 dark:text-purple-400 flex items-center justify-center mx-auto shadow-sm">
              <Network className="w-8 h-8" />
            </div>
            <div className="space-y-1.5">
              <h4 className="text-lg font-bold text-slate-900 dark:text-white">
                No Multi-Member GCF Clusters Detected
              </h4>
              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                All {bgcs.length} candidate BGCs in this sample are currently unclustered singletons under the BiG-SCAPE syntenic distance cutoff (&le; 0.30). Syntenic network clusters form when 2 or more BGCs share homologous Pfam biosynthetic domain architectures.
              </p>
            </div>
            <div>
              <button
                type="button"
                onClick={() => (navigate ? navigate('#/bgcs') : (window.location.hash = '#/bgcs'))}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white font-semibold text-xs transition cursor-pointer focus-visible:ring-2 focus-visible:ring-purple-500 focus-visible:outline-hidden shadow-sm"
              >
                <span>Explore BGCs in Table View &rarr;</span>
              </button>
            </div>
          </div>
        ) : (
          <>
            {/* Floating Zoom Controls Overlay */}
        <div className="absolute top-4 left-4 z-10 flex items-center gap-1 bg-white/90 dark:bg-dark-900/90 border border-slate-200 dark:border-slate-800 rounded-xl p-1 shadow-md backdrop-blur-md">
          <button
            type="button"
            onClick={() => setZoomLevel((prev) => Math.min(3.0, prev + 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
            title="Zoom In (+)"
            aria-label="Zoom in network view"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoomLevel((prev) => Math.max(0.5, prev - 0.25))}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
            title="Zoom Out (-)"
            aria-label="Zoom out network view"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoomLevel(1)}
            className="p-1.5 rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-800 transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
            title="Reset Zoom (100%)"
            aria-label="Reset network zoom"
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
                  stroke={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                  strokeWidth={isClusterActive ? 2 : 1}
                  strokeDasharray={isClusterActive ? 'none' : '4 4'}
                  className="cursor-pointer transition-all duration-150 pointer-events-auto"
                  onMouseEnter={() => setHoveredGcfId(cluster.gcf_id)}
                  onMouseLeave={() => setHoveredGcfId(null)}
                />
              );
            })}
          </g>

          {/* Edges (Rendered in front of family circles) */}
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

          {/* Nodes (Rendered in front of family circles and edges) */}
          <g>
            {filteredNodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const isHovered = hoveredNode?.id === node.id;
              const isFamilyActive = activeGcfId && activeGcfId === node.gcf_id;
              const isStarship = node.is_starship_linked && starshipOverlay;
              const classColor = CLASS_COLORS[node.cluster_class] || '#64748b';

              const baseRadius = 8;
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
                </g>
              );
            })}
          </g>

          {/* Permanent GCF Labels across all clusters - Rendered in front of circles, edges, and nodes */}
          <g className="select-none pointer-events-none">
            {visibleClusters.map((cluster) => {
              const isClusterActive = activeGcfId === cluster.gcf_id;

              return (
                <text
                  key={`cluster_label_${cluster.gcf_id}`}
                  x={cluster.labelX}
                  y={cluster.labelY}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize="12.33"
                  fontWeight="800"
                  fontFamily="'JetBrains Mono', Menlo, monospace"
                  fill="#0e7490"
                  stroke="white"
                  strokeWidth={3}
                  strokeLinejoin="round"
                  paintOrder="stroke fill"
                  className={
                    isClusterActive
                      ? 'fill-cyan-600 dark:fill-cyan-300 stroke-white dark:stroke-slate-950 drop-shadow-md'
                      : 'fill-cyan-700 dark:fill-cyan-300 stroke-white dark:stroke-slate-950 drop-shadow-xs'
                  }
                >
                  {cluster.gcf_id}
                </text>
              );
            })}
          </g>

          {/* Active BGC ID Labels - Strictly rendered on hover or selection of a node, in FRONT of everything */}
          <g className="select-none pointer-events-none">
            {selectedNode && (
              <text
                x={selectedNode.x}
                y={selectedNode.y - 18}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize="12.33"
                fontWeight="800"
                fill="#0e7490"
                stroke="white"
                strokeWidth={3.5}
                strokeLinejoin="round"
                paintOrder="stroke fill"
                className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-md"
                fontFamily="'JetBrains Mono', Menlo, monospace"
              >
                {selectedNode.id}
              </text>
            )}
            {hoveredNode && hoveredNode.id !== selectedNode?.id && (
              <text
                x={hoveredNode.x}
                y={hoveredNode.y - 16}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize="12.33"
                fontWeight="800"
                fill="#0e7490"
                stroke="white"
                strokeWidth={3.5}
                strokeLinejoin="round"
                paintOrder="stroke fill"
                className="dark:fill-cyan-300 dark:stroke-slate-950 drop-shadow-md"
                fontFamily="'JetBrains Mono', Menlo, monospace"
              >
                {hoveredNode.id}
              </text>
            )}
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
                type="button"
                onClick={() => setSelectedNode(null)}
                className="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-white p-1 cursor-pointer rounded-md focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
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
                  className="font-semibold px-2 py-0.5 rounded-md text-white text-caption"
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

              <div className="flex justify-between items-center py-0.5">
                <span className="text-slate-600 dark:text-slate-400">MIBiG hit score:</span>
                {selectedNode.similarity_to_mibig > 0 ? (
                  <span
                    className="font-semibold text-emerald-700 dark:text-emerald-400 text-right truncate max-w-[170px]"
                    title={
                      selectedNode.mibig_compound
                        ? `${selectedNode.mibig_compound} • ${Math.round(selectedNode.similarity_to_mibig > 1 ? selectedNode.similarity_to_mibig : selectedNode.similarity_to_mibig * 100)}%`
                        : undefined
                    }
                  >
                    {Math.round(
                      selectedNode.similarity_to_mibig > 1
                        ? selectedNode.similarity_to_mibig
                        : selectedNode.similarity_to_mibig * 100
                    )}%
                    {selectedNode.mibig_compound && (
                      <span className="text-caption font-normal text-slate-600 dark:text-slate-300 ml-1">
                        ({selectedNode.mibig_compound})
                      </span>
                    )}
                  </span>
                ) : (
                  <span className="text-slate-600 dark:text-slate-400 italic">Novel candidate</span>
                )}
              </div>

              {selectedNode.is_starship_linked && (
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-500 dark:text-slate-400">Mobilome Context:</span>
                  <span className="font-semibold text-amber-700 dark:text-amber-400 flex items-center gap-1">
                    <Sparkles className="w-3.5 h-3.5" />
                    Starship Cargo ({selectedNode.element_id || 'Linked'})
                  </span>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => onInspectBgc(selectedNode.bgc_id)}
              className="mt-4 w-full py-2 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-medium text-xs rounded-lg shadow-md transition-all cursor-pointer flex items-center justify-center gap-1.5 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
            >
              <span>Inspect BGC in Visualizer</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
          </>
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
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-medium transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
                        isFiltered
                          ? 'bg-slate-200 dark:bg-dark-800 border-cyan-500 text-slate-900 dark:text-white shadow-xs'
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
            </div>
          </div>

          {/* Column 3: BiG-SCAPE Syntenic Distances */}
          <div className="space-y-1.5">
            <span className="text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-1">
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
                <span className="px-1.5 py-0.5 rounded-sm bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-500/30 font-mono text-caption font-bold">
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
