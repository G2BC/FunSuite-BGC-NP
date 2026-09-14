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
}

export const GcfNetworkGraph: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { report, setSelectedBgcId } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  // View state & filters
  const [starshipOverlay, setStarshipOverlay] = useState<boolean>(true);
  const [selectedNode, setSelectedNode] = useState<NetworkNode | null>(null);
  const [hoveredNode, setHoveredNode] = useState<NetworkNode | null>(null);
  const [classFilter, setClassFilter] = useState<string>('All');
  const [viewMode, setViewMode] = useState<'all' | 'clustered' | 'starship'>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  const [layoutMode, setLayoutMode] = useState<'concentric' | 'grid' | 'force' | 'radial'>('concentric');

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
        stats: { totalBgcs: mockNodes.length, totalGcfs: 1, clusteredCount: mockNodes.length, starshipCount: 1 },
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

        clustersMeta.push({ gcf_id: gcfKey, label: gcfKey, cx, cy, count: members.length, dominant_class: domClass });

        const clusterR = Math.max(20, 12 + members.length * 4);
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
        });
      });

    } else if (layoutMode === 'radial') {
      // ── Radial (class-sector) layout ─────────────────────────────
      // Group GCFs by dominant biosynthetic class, place each class in a wedge
      const classSectors: Record<string, string[]> = {};
      gcfKeys.forEach((gcfKey) => {
        const members = gcfGroups[gcfKey];
        const classFreq: Record<string, number> = {};
        members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
        const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';
        if (!classSectors[domClass]) classSectors[domClass] = [];
        classSectors[domClass].push(gcfKey);
      });

      const sectorClasses = Object.keys(classSectors).sort();
      const totalSectors = sectorClasses.length;

      sectorClasses.forEach((cls, sIdx) => {
        const sectorKeys = classSectors[cls];
        const sectorStart = (sIdx / totalSectors) * 2 * Math.PI - Math.PI / 2;
        const sectorEnd = ((sIdx + 1) / totalSectors) * 2 * Math.PI - Math.PI / 2;

        sectorKeys.forEach((gcfKey, gIdx) => {
          const members = gcfGroups[gcfKey];
          const t = sectorKeys.length === 1 ? 0.5 : gIdx / (sectorKeys.length - 1);
          const angle = sectorStart + t * (sectorEnd - sectorStart);
          const ringR = 200 + (members.length > 3 ? 60 : members.length > 1 ? 30 : 0);
          const cx = center.x + ringR * Math.cos(angle);
          const cy = center.y + ringR * Math.sin(angle);

          const classFreq: Record<string, number> = {};
          members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
          const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';

          clustersMeta.push({ gcf_id: gcfKey, label: gcfKey, cx, cy, count: members.length, dominant_class: domClass });

          const clusterR = Math.max(22, 14 + members.length * 5);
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
      });

    } else if (layoutMode === 'force') {
      // ── Force-directed layout (spring + Coulomb repulsion) ────────
      // First, seed positions using concentric algorithm
      const innerCount = Math.min(8, numGcfs);
      const middleCount = Math.min(14, Math.max(0, numGcfs - innerCount));

      // Build temporary node positions
      const pos: { x: number; y: number }[] = [];
      gcfKeys.forEach((gcfKey, gIdx) => {
        const members = gcfGroups[gcfKey];
        let ringRadius = 200, angle = 0;
        if (gIdx < innerCount) { ringRadius = 160; angle = (gIdx / innerCount) * 2 * Math.PI; }
        else if (gIdx < innerCount + middleCount) { ringRadius = 280; angle = ((gIdx - innerCount) / Math.max(1, middleCount)) * 2 * Math.PI + 0.25; }
        else { ringRadius = 380; angle = ((gIdx - innerCount - middleCount) / Math.max(1, numGcfs - innerCount - middleCount)) * 2 * Math.PI + 0.5; }
        const clusterR = Math.max(22, 14 + members.length * 5);
        members.forEach((_, mIdx) => {
          const subAngle = (mIdx / members.length) * 2 * Math.PI;
          pos.push({
            x: center.x + ringRadius * Math.cos(angle) + (members.length === 1 ? 0 : clusterR * Math.cos(subAngle)),
            y: center.y + ringRadius * Math.sin(angle) + (members.length === 1 ? 0 : clusterR * Math.sin(subAngle)),
          });
        });
      });

      // Build flat node list for force simulation
      const tempNodes: Array<{ id: string; x: number; y: number; vx: number; vy: number; gcf_id: string; bgc: ConsolidatedBGC }> = [];
      const tempEdges: Array<{ si: number; ti: number }> = [];

      let pIdx = 0;
      gcfKeys.forEach((gcfKey, gIdx) => {
        const members = gcfGroups[gcfKey];
        const startPIdx = pIdx;
        members.forEach((b, mIdx) => {
          tempNodes.push({ id: b.consolidated_id, x: pos[pIdx].x, y: pos[pIdx].y, vx: 0, vy: 0, gcf_id: gcfKey, bgc: b });
          pIdx++;
          if (mIdx > 0) tempEdges.push({ si: startPIdx + mIdx - 1, ti: startPIdx + mIdx });
          if (members.length > 2 && mIdx === members.length - 1) tempEdges.push({ si: startPIdx + mIdx, ti: startPIdx });
        });

        const classFreq: Record<string, number> = {};
        members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
        const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';
        const cx = tempNodes.slice(startPIdx, pIdx).reduce((s, n) => s + n.x, 0) / members.length;
        const cy = tempNodes.slice(startPIdx, pIdx).reduce((s, n) => s + n.y, 0) / members.length;
        clustersMeta.push({ gcf_id: gcfKey, label: gcfKey, cx, cy, count: members.length, dominant_class: domClass });
        void gIdx;
      });

      // Spring + repulsion simulation (200 iterations)
      const REPULSION = 18000;
      const SPRING_LEN = 60;
      const SPRING_K = 0.08;
      const DAMPING = 0.75;
      const DT = 0.6;

      for (let iter = 0; iter < 200; iter++) {
        const fx = new Float64Array(tempNodes.length);
        const fy = new Float64Array(tempNodes.length);

        // Coulomb repulsion between all pairs
        for (let i = 0; i < tempNodes.length; i++) {
          for (let j = i + 1; j < tempNodes.length; j++) {
            const dx = tempNodes[i].x - tempNodes[j].x;
            const dy = tempNodes[i].y - tempNodes[j].y;
            const dist2 = Math.max(1, dx * dx + dy * dy);
            const dist = Math.sqrt(dist2);
            const f = REPULSION / dist2;
            fx[i] += f * dx / dist; fy[i] += f * dy / dist;
            fx[j] -= f * dx / dist; fy[j] -= f * dy / dist;
          }
        }

        // Hooke spring attraction on edges
        for (const { si, ti } of tempEdges) {
          const dx = tempNodes[ti].x - tempNodes[si].x;
          const dy = tempNodes[ti].y - tempNodes[si].y;
          const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
          const f = SPRING_K * (dist - SPRING_LEN);
          fx[si] += f * dx / dist; fy[si] += f * dy / dist;
          fx[ti] -= f * dx / dist; fy[ti] -= f * dy / dist;
        }

        // Center gravity (mild)
        for (let i = 0; i < tempNodes.length; i++) {
          fx[i] += (center.x - tempNodes[i].x) * 0.005;
          fy[i] += (center.y - tempNodes[i].y) * 0.005;
        }

        // Integrate
        for (let i = 0; i < tempNodes.length; i++) {
          tempNodes[i].vx = (tempNodes[i].vx + fx[i] * DT) * DAMPING;
          tempNodes[i].vy = (tempNodes[i].vy + fy[i] * DT) * DAMPING;
          tempNodes[i].x = Math.max(30, Math.min(width - 30, tempNodes[i].x + tempNodes[i].vx * DT));
          tempNodes[i].y = Math.max(30, Math.min(height - 30, tempNodes[i].y + tempNodes[i].vy * DT));
        }
      }

      // Map temp nodes back to NetworkNode[]
      tempNodes.forEach((tn) => {
        const b = tn.bgc;
        nodesList.push({
          id: b.consolidated_id, bgc_id: b.consolidated_id, label: b.consolidated_id,
          cluster_class: b.consensus_class, tier: b.consensus_tier, scaffold: b.scaffold,
          is_starship_linked: !!(b.mobilome?.is_starship_linked), element_id: b.mobilome?.element_id,
          gcf_id: tn.gcf_id, is_singleton: false, similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
          family_size: gcfGroups[tn.gcf_id]?.length || 1,
          x: tn.x, y: tn.y,
        });
      });
      tempEdges.forEach(({ si, ti }) => {
        const src = tempNodes[si], tgt = tempNodes[ti];
        edgesList.push({ source: src.id, target: tgt.id, weight: 0.85, gcf_id: src.gcf_id });
      });

    } else {
      // ── Concentric orbit layout (default) ────────────────────────
      const innerCount = Math.min(8, numGcfs);
      const middleCount = Math.min(16, Math.max(0, numGcfs - innerCount));
      const outerCount = Math.max(0, numGcfs - innerCount - middleCount);

      gcfKeys.forEach((gcfKey, gIdx) => {
        const members = gcfGroups[gcfKey];
        let ringRadius = 160, angle = 0;

        if (gIdx < innerCount) {
          ringRadius = 160; angle = (gIdx / innerCount) * 2 * Math.PI;
        } else if (gIdx < innerCount + middleCount) {
          ringRadius = 280; const subIdx = gIdx - innerCount;
          angle = (subIdx / Math.max(1, middleCount)) * 2 * Math.PI + 0.25;
        } else {
          ringRadius = 400; const subIdx = gIdx - innerCount - middleCount;
          angle = (subIdx / Math.max(1, outerCount)) * 2 * Math.PI + 0.5;
        }

        const cx = center.x + ringRadius * Math.cos(angle);
        const cy = center.y + ringRadius * Math.sin(angle);

        const classFreq: Record<string, number> = {};
        members.forEach((m) => { classFreq[m.consensus_class] = (classFreq[m.consensus_class] || 0) + 1; });
        const domClass = Object.entries(classFreq).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Other';

        clustersMeta.push({ gcf_id: gcfKey, label: gcfKey, cx, cy, count: members.length, dominant_class: domClass });

        const clusterR = Math.max(22, 14 + members.length * 5);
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

    // ── Singletons (outer scatter ring, all modes) ────────────────
    const singletonRadius = layoutMode === 'force' ? 470 : 440;
    singletons.forEach((b, sIdx) => {
      const sAngle = (sIdx / Math.max(1, singletons.length)) * 2 * Math.PI;
      const sx = center.x + singletonRadius * Math.cos(sAngle);
      const sy = center.y + (singletonRadius * 0.6) * Math.sin(sAngle);

      nodesList.push({
        id: b.consolidated_id, bgc_id: b.consolidated_id, label: b.consolidated_id,
        cluster_class: b.consensus_class, tier: b.consensus_tier, scaffold: b.scaffold,
        is_starship_linked: !!(b.mobilome?.is_starship_linked), element_id: b.mobilome?.element_id,
        gcf_id: 'Singleton', is_singleton: true, similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
        family_size: 1,
        x: Math.max(25, Math.min(width - 25, sx)),
        y: Math.max(25, Math.min(height - 25, sy)),
      });
    });

    const starshipCount = nodesList.filter((n) => n.is_starship_linked).length;
    const clusteredCount = nodesList.filter((n) => !n.is_singleton).length;

    return {
      allNodes: nodesList,
      allEdges: edgesList,
      gcfClusters: clustersMeta,
      stats: {
        totalBgcs: nodesList.length,
        totalGcfs: gcfKeys.length,
        clusteredCount,
        starshipCount,
      },
    };
  }, [bgcs, layoutMode]);

  // 2. Filter nodes and edges based on user selections
  const { filteredNodes, filteredEdges, classCounts } = useMemo(() => {
    let resultNodes = allNodes;

    if (viewMode === 'clustered') {
      resultNodes = resultNodes.filter((n) => !n.is_singleton);
    } else if (viewMode === 'starship') {
      resultNodes = resultNodes.filter((n) => n.is_starship_linked);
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
              onClick={() => setLayoutMode('force')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 ${
                layoutMode === 'force'
                  ? 'bg-white dark:bg-dark-800 text-emerald-600 dark:text-emerald-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Force-Directed Layout — Coulomb repulsion + Hooke spring simulation (organic clustering)"
            >
              <Sparkles className="w-3 h-3" />
              <span>Force</span>
            </button>
            <button
              onClick={() => setLayoutMode('radial')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer flex items-center gap-1 ${
                layoutMode === 'radial'
                  ? 'bg-white dark:bg-dark-800 text-purple-600 dark:text-purple-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
              title="Radial Class-Sector Layout — BGC classes arranged in wedge sectors"
            >
              <Compass className="w-3 h-3" />
              <span>Radial</span>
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
              onClick={() => setViewMode('all')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                viewMode === 'all'
                  ? 'bg-white dark:bg-dark-800 text-cyan-600 dark:text-cyan-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              All ({allNodes.length})
            </button>
            <button
              onClick={() => setViewMode('clustered')}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                viewMode === 'clustered'
                  ? 'bg-white dark:bg-dark-800 text-purple-600 dark:text-purple-300 font-bold shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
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
            >
              <Sparkles className="w-3 h-3 text-amber-500" />
              <span>Starship ({stats.starshipCount})</span>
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

          {/* Concentric Guide Orbits */}
          <circle cx={baseWidth / 2} cy={baseHeight / 2 - 10} r={135} fill="none" stroke="#e2e8f0" strokeWidth="1" strokeDasharray="3 4" className="dark:stroke-slate-800/40" />
          <circle cx={baseWidth / 2} cy={baseHeight / 2 - 10} r={235} fill="none" stroke="#e2e8f0" strokeWidth="1" strokeDasharray="3 4" className="dark:stroke-slate-800/40" />
          <circle cx={baseWidth / 2} cy={baseHeight / 2 - 10} r={325} fill="none" stroke="#e2e8f0" strokeWidth="1" strokeDasharray="3 4" className="dark:stroke-slate-800/40" />
          {viewMode === 'all' && (
            <ellipse cx={baseWidth / 2} cy={baseHeight / 2 - 10} rx={390} ry={226} fill="none" stroke="#e2e8f0" strokeWidth="1" strokeDasharray="2 6" className="dark:stroke-slate-800/30" />
          )}

          {/* GCF Cluster Centroids & Labels */}
          <g>
            {gcfClusters.map((cluster) => {
              const isClusterActive = activeGcfId === cluster.gcf_id;
              return (
                <g key={cluster.gcf_id} className="pointer-events-none">
                  <circle
                    cx={cluster.cx}
                    cy={cluster.cy}
                    r={Math.max(26, 14 + cluster.count * 5)}
                    fill={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                    fillOpacity={isClusterActive ? 0.12 : 0.04}
                    stroke={isClusterActive ? '#06b6d4' : '#8b5cf6'}
                    strokeWidth={isClusterActive ? 1.5 : 0.8}
                    strokeDasharray={isClusterActive ? 'none' : '3 3'}
                  />
                  <text
                    x={cluster.cx}
                    y={cluster.cy + 3}
                    textAnchor="middle"
                    fontSize="9"
                    fontWeight="700"
                    fill={isClusterActive ? '#0891b2' : '#94a3b8'}
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                  >
                    {cluster.gcf_id}
                  </text>
                </g>
              );
            })}
          </g>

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
                  {(isSelected || isHovered) && (
                    <g className="pointer-events-none">
                      <rect
                        x={node.x - 55}
                        y={node.y - r - 22}
                        width={110}
                        height={16}
                        rx={4}
                        fill="#0f172a"
                        fillOpacity={0.9}
                      />
                      <text
                        x={node.x}
                        y={node.y - r - 10}
                        textAnchor="middle"
                        fontSize="10"
                        fontWeight="700"
                        fill="#22d3ee"
                        fontFamily="'JetBrains Mono', Menlo, monospace"
                      >
                        {node.label.length > 16 ? node.label.slice(0, 15) + '…' : node.label}
                      </text>
                    </g>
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
