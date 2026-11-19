import React from 'react';
import type { AtlasMap, AtlasView } from '../../utils/clusterAtlas';
import { MAP_HEIGHT } from '../../utils/clusterAtlas';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from '../../utils/colorScales';
import { tierMarkOf } from '../../utils/evidenceTier';
import { classTone } from '../../utils/genomeBgcPrediction';
import { bgcLinkProps } from '../../utils/openBgc';
import { RuleLink } from '../common/RuleLink';
import { RoleSwatch } from './starship/RoleSwatch';

/**
 * A mark for the evidence tier, so the tier never rests on colour: a filled circle for two or more detector types, a ring for one, a dashed ring for an anchor only. A tier word an older report holds (a count
 * of tools) is not comparable and has no mark. Decorative: the code stands beside it.
 */
export const TierMark: React.FC<{ tier: string | null }> = ({ tier }) => {
  const mark = tierMarkOf(tier);
  if (mark === 'filled') {
    return (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" className="inline-block flex-none text-slate-900 dark:text-slate-100">
        <circle cx="5" cy="5" r="4.2" fill="currentColor" />
      </svg>
    );
  }
  if (mark === 'ring' || mark === 'dashed') {
    return (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" className="inline-block flex-none text-slate-900 dark:text-slate-100">
        <circle cx="5" cy="5" r="3.4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeDasharray={mark === 'dashed' ? '2 1.6' : undefined} />
      </svg>
    );
  }
  return null;
};

const GeneMap: React.FC<{ map: AtlasMap }> = ({ map }) => (
  <svg width={map.width} height={MAP_HEIGHT} viewBox={`0 0 ${map.width.toFixed(1)} ${MAP_HEIGHT}`} aria-hidden="true" className="block">
    <line x1="0" y1={MAP_HEIGHT / 2} x2={map.width} y2={MAP_HEIGHT / 2} className="stroke-slate-500 dark:stroke-slate-400" strokeWidth="0.6" />
    {map.genes.map((gene) => {
      const colour = ANNOTATION_ROLE_COLORS[gene.role ?? ''] ?? ANNOTATION_ROLE_FALLBACK;
      return gene.open ? (
        <polygon key={gene.locusTag} points={gene.points} className="fill-white stroke-slate-500 dark:fill-dark-900 dark:stroke-slate-400" strokeWidth="0.6" />
      ) : (
        <polygon key={gene.locusTag} points={gene.points} fill={colour.bg} stroke={colour.border} strokeWidth="0.6" />
      );
    })}
  </svg>
);

/**
 * The gene map of every cluster of a genome (T804; the function `atlas` of `docs/redesign/tools/build_dashboards.py`): a row for each class, in it a small map for each cluster at ONE scale (the bar of the
 * key is 10 kb), every gene an arrow in its direction coloured by its role, and under the map the cluster's id with its tier mark and its curated label, and the entry's name for an S1 or S2 match. A map
 * is a link to its cluster. The role is never told by colour alone: a scaffold-biosynthesis gene is taller, a gene of unknown role is an outline, the key names every role and the cluster's own views
 * give each gene's role as text. The geometry is `utils/clusterAtlas.ts`.
 */
export const ClusterAtlas: React.FC<{ view: AtlasView }> = ({ view }) => (
  <div>
    <p className="m-0 mb-2 flex items-center gap-2 text-caption text-slate-600 dark:text-slate-400" aria-label="Scale: the bar is 10 kb">
      <i aria-hidden="true" className="block h-1 bg-slate-700 dark:bg-slate-300" style={{ width: view.scalePx }} />
      10 kb
    </p>
    <div className="grid gap-3">
      {view.rows.map((row) => (
        <div key={row.classWord} role="group" aria-label={`${row.classWord}: ${row.count} ${row.count === 1 ? 'cluster' : 'clusters'}`} className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-3 max-[699px]:grid-cols-1 max-[699px]:gap-1">
          <p className="m-0 flex items-baseline gap-1.5 text-xs font-semibold text-slate-900 dark:text-slate-100">
            <span className="dv-key" style={{ '--c': classTone(row.classWord) } as React.CSSProperties} aria-hidden="true" />
            {row.classWord}
            <span className="font-normal text-slate-600 dark:text-slate-400">{row.count}</span>
          </p>
          <div className="flex flex-wrap gap-x-4 gap-y-2.5">
            {row.maps.map((map) => (
              <a
                key={map.clusterId}
                {...bgcLinkProps(map.clusterId)}
                aria-label={map.words}
                title={map.words}
                className="flex max-w-[16rem] flex-col gap-0.5 rounded px-0.5 py-0.5 text-xs text-slate-900 no-underline hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-dark-800 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                <GeneMap map={map} />
                <span className="inline-flex items-center gap-1.5 font-mono text-caption">
                  <TierMark tier={map.tier} />
                  {map.shortId}
                  {map.label !== null && <span className="rounded border border-slate-500 px-1 font-mono text-caption dark:border-slate-400">{map.label}</span>}
                </span>
                {map.entry !== null && <span className="line-clamp-2 text-caption text-slate-600 dark:text-slate-400">{map.entry}</span>}
              </a>
            ))}
          </div>
        </div>
      ))}
    </div>
    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-slate-600 dark:text-slate-400">
      <span className="font-medium">
        Genes by role <RuleLink id="BA-11" />
      </span>
      {view.roles.map((role) => (
        <span key={role.role} className="inline-flex items-center gap-1.5">
          <RoleSwatch role={role.role} />
          {role.words}
        </span>
      ))}
    </div>
    {(view.tiers.length > 0 || view.labelled) && (
      <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-slate-600 dark:text-slate-400">
        {view.tiers.length > 0 && (
          <span className="font-medium">
            Consensus tier <RuleLink id="BM-9" />
          </span>
        )}
        {view.tiers.map((tier) => (
          <span key={tier} className="inline-flex items-center gap-1.5 text-slate-900 dark:text-slate-100">
            <TierMark tier={tier} />
            <span className="font-mono">{tier}</span>
          </span>
        ))}
        {view.labelled && (
          <span className="inline-flex items-center gap-1.5">
            <span className="rounded border border-slate-500 px-1 font-mono dark:border-slate-400">S1</span>to<span className="rounded border border-slate-500 px-1 font-mono dark:border-slate-400">S3</span>curated label <RuleLink id="BA-31" />
          </span>
        )}
      </div>
    )}
  </div>
);
