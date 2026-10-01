import React, { useRef, useState, useMemo } from 'react';
import { Network, ExternalLink, Award, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ExportButton } from '../common/ExportButton';
import { INK_LIGHT, getGeneRoleColor, readableTextColor } from '../../utils/colorScales';

// The reference gene boxes are one fixed violet: their label takes the ink that reads on it (both themes).
const REFERENCE_FILL = '#8b5cf6';
const REFERENCE_INK = readableTextColor(REFERENCE_FILL);
import { mibigHitScore, mibigHitScoreLabel } from '../../utils/mibigScore';
import { funbgcsEntryOf } from '../../utils/funbgcs';
import { knownClusterHit } from '../../utils/novelty';
import { FunbgcsEntryCard } from '../common/FunbgcsEntry';

export const SyntenyTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const [zoomLevel, setZoomLevel] = useState<number>(1);
  // The MIBiG hit only: FunBGCeX's FunBGCs entry is a different reference and is shown apart (T134).
  const hit = knownClusterHit(bgc);
  const funbgcs = funbgcsEntryOf(bgc);
  const hitScore = mibigHitScore(hit);
  const hitScoreLabel = mibigHitScoreLabel(hit);

  const syntenyPairs = useMemo(() => {
    if (!hit) return [];
    return hit.synteny_genes || [];
  }, [hit]);

  // Set of locus tags with detected synteny
  const syntenyLocusTags = useMemo(() => {
    const set = new Set<string>();
    syntenyPairs.forEach((pair, idx) => {
      const g = bgc.genes.find((gene) => gene.locus_tag === pair.source_locus) || bgc.genes[idx];
      if (g?.locus_tag) {
        set.add(g.locus_tag);
      }
    });
    return set;
  }, [syntenyPairs, bgc.genes]);

  if (!hit) {
    return (
      <div className="space-y-4">
        <div className="py-12 text-center text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-dark-950/40 rounded-2xl border border-slate-200 dark:border-slate-800 p-6">
          <Award className="w-8 h-8 text-cyan-700 dark:text-cyan-500 mx-auto mb-2 opacity-80" />
          <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">No MIBiG Homolog Recorded</h4>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 max-w-md mx-auto">
            No MIBiG reference cluster passed the DIAMOND search for this locus, so no homolog is reported. A cluster without a recorded hit is a candidate for follow-up, not a confirmed novel pathway.
          </p>
        </div>
        {funbgcs && <FunbgcsEntryCard view={funbgcs} />}
      </div>
    );
  }

  // Synteny Visualization Dimensions
  const baseWidth = 920;
  const height = 260;
  const topTrackY = 55;
  const bottomTrackY = 190;
  const span = Math.max(1, bgc.max_end - bgc.max_start);

  const currentWidth = Math.max(baseWidth, Math.round(baseWidth * zoomLevel));

  const scaleX = (bp: number) => {
    return 60 + ((bp - bgc.max_start) / span) * (currentWidth - 120);
  };

  return (
    <div className="space-y-4">
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <Award className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
              MIBiG Synteny: {hit.compound || hit.accession}
            </h4>
            {hitScore !== null && (
              <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30 font-mono text-xs font-bold">
                {hitScore}% {hitScoreLabel}
              </span>
            )}
            {hit.matched_genes_count !== undefined && (
              <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                ({hit.matched_genes_count}/{hit.total_query_genes ?? bgc.genes.length} query genes, {hit.matched_mibig_count ?? hit.matched_genes_count}/{hit.total_mibig_genes ?? '?'} MIBiG)
              </span>
            )}
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">{hit.description}</p>
        </div>

        <div className="flex items-center gap-2">
          {/* Zoom controls */}
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 rounded-lg p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setZoomLevel((prev) => Math.min(3.0, prev + 0.25))}
              className="p-1 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
              title="Zoom In"
              aria-label="Zoom in synteny alignment"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setZoomLevel((prev) => Math.max(0.75, prev - 0.25))}
              className="p-1 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
              title="Zoom Out"
              aria-label="Zoom out synteny alignment"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setZoomLevel(1)}
              className="p-1 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
              title="Reset Zoom"
              aria-label="Reset synteny alignment zoom"
            >
              <RotateCcw className="w-3 h-3" />
            </button>
            <span className="px-1.5 py-0.5 text-xs font-mono font-bold text-slate-600 dark:text-slate-300 border-l border-slate-300 dark:border-slate-800 ml-0.5">
              {Math.round(zoomLevel * 100)}%
            </span>
          </div>

          <a
            href={`https://mibig.secondarymetabolites.org/repository/${hit.accession}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs text-cyan-700 dark:text-cyan-400 hover:text-cyan-900 dark:hover:text-cyan-300 transition-colors focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
          >
            <span>MIBiG Entry</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
          <ExportButton
            targetRef={svgRef}
            filename={`${bgc.consolidated_id}_synteny`}
            size="sm"
            title={`MIBiG Synteny: ${bgc.consolidated_id} vs ${hit.accession} (${hit.compound || 'MIBiG Compound'})`}
            subtitle={`${hitScoreLabel}: ${hitScore ?? 'n/a'}% • ${hit.description || 'MIBiG reference cluster alignment'}`}
            metadata="FunSuite-BGC-Map Synteny"
            legend={[
              { label: 'Query Gene', color: '#6366f1' },
              { label: 'MIBiG Homolog', color: '#06b6d4' },
              { label: 'Synteny Ortholog Match', color: '#10b981' },
            ]}
          />
        </div>
      </div>

      {/* Dual Track Synteny SVG */}
      <div className="overflow-x-auto bg-slate-50 dark:bg-dark-950 rounded-xl border border-slate-200 dark:border-slate-800 p-2">
        <svg
          ref={svgRef}
          width={zoomLevel === 1 ? '100%' : currentWidth}
          height={height}
          viewBox={`0 0 ${currentWidth} ${height}`}
          style={{ minWidth: zoomLevel === 1 ? undefined : `${currentWidth}px` }}
          className="select-none font-sans"
        >
          {/* Track 1 Label (Query BGC) */}
          <text x={20} y={topTrackY - 18}
            fontSize="12.33" fontWeight="700"
            fontFamily="'JetBrains Mono', Menlo, monospace"
            className="fill-slate-800 dark:fill-slate-100"
          >
            Query: {bgc.consolidated_id} ({bgc.consensus_class})
          </text>
          <line x1={50} y1={topTrackY} x2={currentWidth - 50} y2={topTrackY} stroke="#94a3b8" strokeWidth={2} />

          {/* Track 2 Label (MIBiG Reference) */}
          <text x={20} y={bottomTrackY + 30}
            fontSize="12.33" fontWeight="700"
            fontFamily="'JetBrains Mono', Menlo, monospace"
            className="fill-purple-700 dark:fill-purple-300"
          >
            Reference: {hit.accession} ({hit.compound || 'MIBiG Compound'})
          </text>
          <line x1={50} y1={bottomTrackY} x2={currentWidth - 50} y2={bottomTrackY} stroke="#475569" strokeWidth={2} />

          {/* Synteny Connecting Trapezoids */}
          <g>
            {syntenyPairs.map((pair, idx) => {
              const queryGene = bgc.genes.find((g) => g.locus_tag === pair.source_locus) || bgc.genes[idx];
              if (!queryGene) return null;

              const qx1 = scaleX(queryGene.start);
              const qx2 = scaleX(queryGene.end);
              // Synteny reference coordinates simulated proportionally
              const rx1 = qx1 + (idx % 2 === 0 ? 10 : -10);
              const rx2 = qx2 + (idx % 2 === 0 ? 15 : -5);

              const idt = pair.identity;
              const opacity = Math.max(0.2, idt / 100);

              return (
                <g key={idx}>
                  <polygon
                    points={`${qx1},${topTrackY + 12} ${qx2},${topTrackY + 12} ${rx2},${bottomTrackY - 12} ${rx1},${bottomTrackY - 12}`}
                    fill="url(#syntenyGradient)"
                    fillOpacity={opacity * 0.4}
                    stroke="#06b6d4"
                    strokeWidth={1}
                    strokeOpacity={opacity * 0.7}
                  />
                  <text
                    x={(qx1 + rx1) / 2 + 15}
                    y={(topTrackY + bottomTrackY) / 2}
                    textAnchor="middle"
                    fontSize="12.33"
                    fontWeight="700"
                    className="fill-cyan-700 dark:fill-cyan-400"
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                  >
                    {idt.toFixed(0)}%
                  </text>
                </g>
              );
            })}
            {syntenyPairs.length === 0 && (
              <text
                x={currentWidth / 2}
                y={(topTrackY + bottomTrackY) / 2 + 4}
                textAnchor="middle"
                fontSize="12.33"
                fontWeight="500"
                fontFamily="'Inter', -apple-system, sans-serif"
                className="fill-slate-500 dark:fill-slate-400 select-none"
              >
                Pairwise gene synteny coordinates unavailable for this MIBiG entry ({hitScoreLabel}: {hitScore ?? 'n/a'}%)
              </text>
            )}
          </g>

          {/* Query Genes (Top Track 1) */}
          <g>
            {bgc.genes.map((g) => {
              const gx1 = scaleX(g.start);
              const gx2 = scaleX(g.end);
              const gw = Math.max(14, gx2 - gx1);
              const color = getGeneRoleColor(g).bg;
              const hasSynteny = syntenyLocusTags.has(g.locus_tag);

              return (
                <rect
                  key={`rect_${g.locus_tag}`}
                  x={gx1}
                  y={topTrackY - 10}
                  width={gw}
                  height={20}
                  rx={3}
                  fill={color}
                  stroke={hasSynteny ? '#06b6d4' : '#ffffff'}
                  strokeWidth={hasSynteny ? 2 : 1}
                >
                  <title>{`${g.locus_tag} (${g.gene_name || g.product || 'Unknown'})${hasSynteny ? ' • Synteny Homolog' : ''}`}</title>
                </rect>
              );
            })}
          </g>

          {/* Query Gene Locus Tag Labels - Shown only when synteny is detected; fitted inside respective genes */}
          <g className="pointer-events-none select-none">
            {bgc.genes.map((g) => {
              // Show only locus_tag when synteny is detected
              if (!syntenyLocusTags.has(g.locus_tag)) return null;

              const gx1 = scaleX(g.start);
              const gx2 = scaleX(g.end);
              const gw = Math.max(14, gx2 - gx1);
              const availableWidth = Math.max(8, gw - 6);
              if (availableWidth < 14) return null;

              const fontSize = 12.33;
              const charWidthRatio = 0.58;
              const naturalTextWidth = g.locus_tag.length * (fontSize * charWidthRatio);
              const needsCompress = naturalTextWidth > availableWidth;
              if (needsCompress && availableWidth < 20) return null;

              const ink = getGeneRoleColor(g).text;

              return (
                <text
                  key={`text_${g.locus_tag}`}
                  x={gx1 + gw / 2}
                  y={topTrackY + 3.5}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize="12.33"
                  fontFamily="'JetBrains Mono', Menlo, monospace"
                  fontWeight="700"
                  fill={ink}
                  className={ink === INK_LIGHT ? 'drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]' : undefined}
                  textLength={needsCompress ? availableWidth : undefined}
                  lengthAdjust="spacingAndGlyphs"
                >
                  {g.locus_tag}
                </text>
              );
            })}
          </g>

          {/* Reference Genes (Bottom Track) */}
          <g>
            {syntenyPairs.map((pair, idx) => {
              const queryGene = bgc.genes.find((g) => g.locus_tag === pair.source_locus) || bgc.genes[idx];
              if (!queryGene) return null;
              const rx1 = scaleX(queryGene.start) + (idx % 2 === 0 ? 10 : -10);
              const rx2 = scaleX(queryGene.end) + (idx % 2 === 0 ? 15 : -5);
              const rw = Math.max(14, rx2 - rx1);
              const availableWidth = Math.max(8, rw - 6);
              if (availableWidth < 14) return null;

              const fontSize = 12.33;
              const charWidthRatio = 0.58;
              const naturalTextWidth = pair.target_locus.length * (fontSize * charWidthRatio);
              const needsCompress = naturalTextWidth > availableWidth;
              if (needsCompress && availableWidth < 20) return null;

              return (
                <g key={idx}>
                  <rect
                    x={rx1}
                    y={bottomTrackY - 10}
                    width={rw}
                    height={20}
                    rx={3}
                    fill={REFERENCE_FILL}
                    stroke="#c084fc"
                    strokeWidth={1}
                  >
                    <title>{`${pair.target_locus} (MIBiG ${hit.accession} • ${pair.identity.toFixed(0)}% synteny match)`}</title>
                  </rect>
                  <text
                    x={rx1 + rw / 2}
                    y={bottomTrackY + 3.5}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize="12.33"
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    fontWeight="700"
                    fill={REFERENCE_INK}
                    className={REFERENCE_INK === INK_LIGHT ? 'pointer-events-none drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]' : 'pointer-events-none'}
                    textLength={needsCompress ? availableWidth : undefined}
                    lengthAdjust="spacingAndGlyphs"
                  >
                    {pair.target_locus}
                  </text>
                </g>
              );
            })}
          </g>

          {/* Gradient Definition */}
          <defs>
            <linearGradient id="syntenyGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#06b6d4" />
              <stop offset="100%" stopColor="#8b5cf6" />
            </linearGradient>
          </defs>
        </svg>
      </div>
    </div>
    {funbgcs && <FunbgcsEntryCard view={funbgcs} />}
    </div>
  );
};
