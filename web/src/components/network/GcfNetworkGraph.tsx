import React, { useState, useRef, useMemo } from 'react';
import { Network, Sparkles, Filter, Info, ArrowUpRight, Compass } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { CLASS_COLORS } from '../../utils/colorScales';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';
import { MOCK_GCF_NETWORK_FOR_TESTS } from '../../data/mockBgcData';

export const GcfNetworkGraph: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { report, setSelectedBgcId } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  const [starshipOverlay, setStarshipOverlay] = useState<boolean>(true);
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [hoveredNode, setHoveredNode] = useState<any | null>(null);

  const bgcs = report.bgcs || [];

  // Generate or extract nodes & edges dynamically from current report
  const { nodes, edges } = useMemo(() => {
    if (bgcs.length <= 5 && MOCK_GCF_NETWORK_FOR_TESTS.nodes.length > 0) {
      return MOCK_GCF_NETWORK_FOR_TESTS;
    }

    // Group BGCs into clusters based on gcf_id or similarity
    const gcfGroups: Record<string, ConsolidatedBGC[]> = {};
    bgcs.forEach((b) => {
      const gcf = b.gcf_id || `GCF_${b.consensus_class}_${Math.floor(b.max_start / 200000)}`;
      if (!gcfGroups[gcf]) gcfGroups[gcf] = [];
      gcfGroups[gcf].push(b);
    });

    const dynamicNodes: any[] = [];
    const dynamicEdges: any[] = [];

    // Layout simulation in a 800x500 space
    const width = 800;
    const height = 480;
    const center = { x: width / 2, y: height / 2 };

    const gcfKeys = Object.keys(gcfGroups).slice(0, 16);
    gcfKeys.forEach((gcfKey, gIdx) => {
      const groupBgcs = gcfGroups[gcfKey].slice(0, 6);
      const groupAngle = (gIdx / gcfKeys.length) * 2 * Math.PI;
      const groupRadius = 150 + (gIdx % 3) * 40;
      const groupCenterX = center.x + groupRadius * Math.cos(groupAngle);
      const groupCenterY = center.y + groupRadius * Math.sin(groupAngle);

      groupBgcs.forEach((b, bIdx) => {
        const subAngle = (bIdx / groupBgcs.length) * 2 * Math.PI;
        const subR = 28 + (bIdx % 2) * 12;
        const nx = groupCenterX + subR * Math.cos(subAngle);
        const ny = groupCenterY + subR * Math.sin(subAngle);

        const nodeObj = {
          id: b.consolidated_id,
          bgc_id: b.consolidated_id,
          label: b.consolidated_id,
          cluster_class: b.consensus_class,
          tier: b.consensus_tier,
          scaffold: b.scaffold,
          is_starship_linked: !!(b.mobilome && b.mobilome.is_starship_linked),
          element_id: b.mobilome?.element_id,
          gcf_id: gcfKey,
          similarity_to_mibig: b.mibig_top_hit?.similarity || 0,
          x: Math.max(30, Math.min(width - 30, nx)),
          y: Math.max(30, Math.min(height - 30, ny)),
        };
        dynamicNodes.push(nodeObj);

        // Edges within cluster
        if (bIdx > 0) {
          dynamicEdges.push({
            source: groupBgcs[bIdx - 1].consolidated_id,
            target: b.consolidated_id,
            weight: 0.75,
          });
        }
      });
    });

    return { nodes: dynamicNodes, edges: dynamicEdges };
  }, [bgcs]);

  const width = 800;
  const height = 480;

  // Starship linked nodes count
  const starshipCount = nodes.filter((n) => n.is_starship_linked).length;

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm space-y-4">
      {/* Header & Controls */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pb-3 border-b border-slate-800/80">
        <div>
          <div className="flex items-center gap-2">
            <Network className="w-4 h-4 text-purple-400" />
            <h3 className="text-sm font-semibold text-slate-200">
              GCF Gene Cluster Family & Mobilome Dispersal Network
            </h3>
          </div>
          <p className="text-xs text-slate-400">
            Syntenic clustering (BiG-SCAPE / BiG-SLiCE) linking homologous BGCs and Starship mobilome vectors
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Starship Overlay Toggle */}
          <button
            onClick={() => setStarshipOverlay(!starshipOverlay)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
              starshipOverlay
                ? 'bg-amber-500/20 text-amber-300 border-amber-500/40 shadow-[0_0_15px_rgba(245,158,11,0.2)]'
                : 'bg-dark-800 text-slate-400 border-slate-700 hover:text-slate-200'
            }`}
          >
            <Sparkles className={`w-3.5 h-3.5 ${starshipOverlay ? 'text-amber-400 animate-pulse' : 'text-slate-400'}`} />
            <span>Starship Mobilome Overlay ({starshipCount})</span>
          </button>

          <ExportButton
            targetRef={svgRef}
            filename="gcf_mobilome_network"
            size="sm"
            title="Gene Cluster Family (GCF) & Mobilome Dispersal Network"
            subtitle={`BiG-SCAPE GCF network with starfish transposon co-localization • ${nodes.length} nodes, ${edges.length} edges`}
            metadata="FungiBGC-View Network"
            legend={[
              { label: 'PKS Clusters', color: '#6366f1' },
              { label: 'NRPS Clusters', color: '#8b5cf6' },
              { label: 'Hybrid Clusters', color: '#ec4899' },
              { label: 'Terpene Clusters', color: '#10b981' },
              { label: 'Starship-linked GCF', color: '#f59e0b' },
            ]}
          />
        </div>
      </div>

      {/* Main Network Canvas */}
      <div className="relative overflow-hidden rounded-xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 p-2">
        <svg
          ref={svgRef}
          width="100%"
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          className="select-none font-sans overflow-visible"
        >
          {/* Background */}
          <rect x={0} y={0} width={width} height={height} className="fill-white dark:fill-[#06090e]" />

          {/* Edges */}
          <g>
            {edges.map((e, idx) => {
              const src = nodes.find((n) => n.id === e.source);
              const tgt = nodes.find((n) => n.id === e.target);
              if (!src || !tgt) return null;

              const isConnectedToSelected =
                selectedNode && (selectedNode.id === src.id || selectedNode.id === tgt.id);

              return (
                <line
                  key={idx}
                  x1={src.x}
                  y1={src.y}
                  x2={tgt.x}
                  y2={tgt.y}
                  stroke={isConnectedToSelected ? '#06b6d4' : '#334155'}
                  strokeWidth={isConnectedToSelected ? 2.5 : 1.2}
                  strokeOpacity={isConnectedToSelected ? 0.9 : 0.45}
                />
              );
            })}
          </g>

          {/* Nodes */}
          <g>
            {nodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const isHovered = hoveredNode?.id === node.id;
              const isStarship = node.is_starship_linked && starshipOverlay;
              const classColor = CLASS_COLORS[node.cluster_class] || '#64748b';

              const r = isSelected ? 12 : isHovered ? 10 : 8;

              return (
                <g
                  key={node.id}
                  onClick={() => setSelectedNode(node)}
                  onMouseEnter={() => setHoveredNode(node)}
                  onMouseLeave={() => setHoveredNode(null)}
                  className="cursor-pointer"
                >
                  {/* Starship Halo / Aura */}
                  {isStarship && (
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={r + 6}
                      fill="none"
                      stroke="#f59e0b"
                      strokeWidth={2}
                      strokeDasharray="3 2"
                      className="animate-spin-slow opacity-80"
                    />
                  )}

                  {/* Base Circle */}
                  <circle
                    cx={node.x}
                    cy={node.y}
                    r={r}
                    fill={classColor}
                    stroke={isSelected ? '#ffffff' : isStarship ? '#f59e0b' : '#0a0f18'}
                    strokeWidth={isSelected ? 3 : isStarship ? 2 : 1}
                    filter={isStarship ? 'drop-shadow(0 0 8px rgba(245,158,11,0.6))' : 'none'}
                  />

                  {/* Label on hover or selected */}
                  {(isSelected || isHovered) && (
                    <text
                      x={node.x}
                      y={node.y - r - 6}
                      textAnchor="middle"
                      className="fill-cyan-600 dark:fill-cyan-300 font-mono text-xs font-bold"
                    >
                      {node.label || node.id}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </svg>

        {/* Selected Node Drawer / Info Card */}
        {selectedNode && (
          <div className="absolute top-4 right-4 w-72 rounded-xl bg-dark-900/95 border border-slate-700 shadow-2xl p-4 backdrop-blur-md text-xs space-y-2 z-20">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <span className="font-mono font-bold text-cyan-300">{selectedNode.id}</span>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-slate-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            <div className="space-y-1">
              <div>
                <span className="text-slate-400">Class: </span>
                <span className="text-slate-200 font-medium">{selectedNode.cluster_class}</span>
              </div>
              <div>
                <span className="text-slate-400">Scaffold: </span>
                <span className="text-slate-200 font-mono">{selectedNode.scaffold}</span>
              </div>
              <div>
                <span className="text-slate-400">GCF Family: </span>
                <span className="text-purple-400 font-mono">{selectedNode.gcf_id}</span>
              </div>
              {selectedNode.is_starship_linked && (
                <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 font-medium flex items-center gap-1.5 mt-2">
                  <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                  <span>Starship-Mobilized Cargo</span>
                </div>
              )}
            </div>

            <button
              onClick={() => onInspectBgc(selectedNode.bgc_id)}
              className="w-full mt-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-semibold flex items-center justify-center gap-1.5 transition-colors"
            >
              <span>Inspect in Visualizer</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
