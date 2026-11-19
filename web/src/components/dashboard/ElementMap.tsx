import React from 'react';
import { RuleLink } from '../common/RuleLink';
import { bgcLinkProps, viewLinkProps } from '../../utils/openBgc';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from '../../utils/colorScales';
import { LANE_PX } from '../../utils/flagLayout';
import { flagsHeight } from '../../utils/elementMap';
import type { MapFlag, MapRow } from '../../utils/elementMap';
import type { MapFigure } from '../../utils/starshipDashboard';
import { RoleSwatch } from './starship/RoleSwatch';
import { StateMark } from './starship/StateMark';

/** The mark at the foot of a flag's stem: a diamond for a captain, a triangle for any other component. Decorative (`aria-hidden`); the flag's words say what it is. */
const FlagMark: React.FC<{ captain: boolean }> = ({ captain }) => (
  <svg className="flex-none" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" focusable="false">
    {captain ? <path d="M5 0.5L9.5 5 5 9.5 0.5 5z" fill="#9333ea" stroke="#6b21a8" /> : <path d="M5 1L9.3 9H0.7z" fill="#9333ea" stroke="#6b21a8" />}
  </svg>
);

const FLAG_CLASS = 'dv-flag absolute inline-flex items-center gap-[5px] whitespace-nowrap rounded px-0.5 text-caption leading-6 text-slate-900 no-underline dark:text-slate-100';
const RING = 'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

const Flag: React.FC<{ flag: MapFlag }> = ({ flag }) => {
  const style = { left: `${flag.left}%`, bottom: flag.lane * LANE_PX + 6, transform: flag.leftOfStem ? 'translateX(calc(-100% + 6px))' : 'translateX(-6px)', ['--lane' as string]: flag.lane } as React.CSSProperties;
  const words = (
    <>
      <span>{flag.name}</span>
      <StateMark state={flag.state} />
      <span className="sr-only">, {flag.stateWord}</span>
    </>
  );
  const inner = flag.leftOfStem ? (
    <>
      {words}
      <FlagMark captain={flag.captain} />
    </>
  ) : (
    <>
      <FlagMark captain={flag.captain} />
      {words}
    </>
  );
  const className = `${FLAG_CLASS}${flag.leftOfStem ? ' dv-flag-left' : ''}`;
  if (flag.locusTag === null) {
    return (
      <span className={className} title={flag.title} style={style}>
        {inner}
      </span>
    );
  }
  const link = viewLinkProps('genes', { gene: flag.locusTag });
  return (
    <a {...link} className={`${className} hover:bg-slate-100 dark:hover:bg-dark-800 ${RING}`} title={flag.title} style={style}>
      {inner}
    </a>
  );
};

const Row: React.FC<{ row: MapRow; index: number }> = ({ row, index }) => (
  <div className={`relative ${index > 0 ? 'mt-3.5 border-t border-dashed border-slate-300 pt-2.5 dark:border-slate-700' : ''}`}>
    {row.flags.length > 0 && (
      <div className="relative" style={{ height: flagsHeight(row.lanes) }}>
        {row.flags.map((flag) => (
          <Flag key={flag.key} flag={flag} />
        ))}
      </div>
    )}
    <div aria-hidden="true" className="relative h-[18px] border-b border-slate-200 text-caption text-slate-600 dark:border-slate-800 dark:text-slate-400">
      {row.ticks.map((tick) => (
        <span
          key={tick.left}
          className={`absolute bottom-0 whitespace-nowrap pb-[5px] leading-[13px] after:absolute after:bottom-0 after:h-1 after:w-px after:bg-slate-500 after:content-[''] dark:after:bg-slate-400 ${
            tick.side === 'start' ? 'after:left-0' : tick.side === 'end' ? '-translate-x-full after:right-0' : '-translate-x-1/2 after:left-1/2'
          }`}
          style={{ left: `${tick.left}%` }}
        >
          {tick.label}
        </span>
      ))}
    </div>
    <svg className="mt-[3px] block h-8 w-full" viewBox="0 0 1000 32" preserveAspectRatio="none" role="img" aria-label={`Genes of the element, ${row.words}`}>
      <line x1="0" y1="16" x2="1000" y2="16" style={{ stroke: 'var(--dv-edge)' }} strokeWidth="1" vectorEffect="non-scaling-stroke" />
      {row.genes.map((gene) => {
        const colour = gene.role === null ? ANNOTATION_ROLE_FALLBACK : (ANNOTATION_ROLE_COLORS[gene.role] ?? ANNOTATION_ROLE_FALLBACK);
        return (
          <polygon
            key={`${gene.locusTag}:${gene.points}`}
            points={gene.points}
            style={gene.outline ? { fill: 'var(--dv-surface)', stroke: 'var(--dv-edge)' } : { fill: colour.bg, stroke: colour.border }}
            strokeDasharray={gene.outline ? '3 2' : undefined}
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          >
            <title>{gene.title}</title>
          </polygon>
        );
      })}
    </svg>
    {row.brackets.length > 0 && (
      <div className="relative h-7">
        {row.brackets.map((bracket) => (
          <a
            key={bracket.clusterId}
            {...bgcLinkProps(bracket.clusterId)}
            aria-label={bracket.name}
            className={`absolute top-0.5 h-[7px] rounded-b-[4px] border-[1.5px] border-t-0 border-slate-900 no-underline dark:border-slate-100 ${RING} group`}
            style={{ left: `${bracket.left}%`, width: `${bracket.width}%` }}
          >
            {bracket.label !== null && (
              <span className={`absolute top-[7px] inline-flex items-center gap-2 whitespace-nowrap text-caption leading-[18px] text-slate-900 dark:text-slate-100 ${bracket.right ? 'right-0' : 'left-0'}`}>
                <b className="font-semibold">{bracket.label.classWord}</b>
                <span className="font-mono text-slate-600 group-hover:text-cyan-700 group-hover:underline dark:text-slate-400 dark:group-hover:text-cyan-400">{bracket.label.shortId}</span>
              </span>
            )}
          </a>
        ))}
      </div>
    )}
  </div>
);

/**
 * The element map, the hero of the Starship dashboard (T801; the function `element_map` of `docs/redesign/tools/build_dashboards.py`, `docs/redesign/proposal.md` section 6.4): the whole element on one
 * ruler, every gene an arrow in its direction and the colour of its role (an unknown role an outline, scaffold biosynthesis taller), the captain and each Starship component flagged above its gene with
 * its family and the mark of its state, and a detected cluster as a bracket under its genes. The geometry is `utils/elementMap.ts` and the lanes of the labels `utils/flagLayout.ts` (pure, tested); this
 * file only draws it, in percentages of the row, so the map follows the width of the page. An element longer than 250 kb is drawn in rows at one scale. Below 1100 px the map keeps 1000 px and scrolls in its own
 * labelled region. A flag is a link to its gene in the Genes view and a bracket a link to its cluster; every gene names itself (its locus tag, product and role) on hover.
 */
export const ElementMap: React.FC<{ figure: MapFigure }> = ({ figure }) => {
  const hasControls = figure.map.rows.some((row) => row.brackets.length > 0 || row.flags.some((flag) => flag.locusTag !== null));
  return (
    <section aria-labelledby="element-map-heading" className="rounded-lg border border-slate-200 bg-white px-4 pb-2.5 pt-3 dark:border-slate-800 dark:bg-dark-900">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-5 gap-y-1">
        <h2 id="element-map-heading" className="m-0 text-lg font-semibold text-slate-900 dark:text-slate-100">
          <span className="mr-0.5 text-3xl font-semibold leading-none tracking-tight">{figure.length.toLocaleString('en-US')}</span> bp
        </h2>
        {figure.facts.map((fact) => (
          <span key={fact} className="text-xs text-slate-600 dark:text-slate-400">
            {fact}
          </span>
        ))}
      </div>
      <div role="region" aria-label="Map of the element" tabIndex={hasControls ? undefined : 0} className={`min-w-0 max-[1099px]:overflow-x-auto max-[1099px]:relative ${RING}`}>
        <div className="max-[1099px]:min-w-[1000px]">
          {figure.map.rows.map((row, index) => (
            <Row key={row.from} row={row} index={index} />
          ))}
        </div>
      </div>
      {figure.legend.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-200 pt-1.5 text-caption text-slate-900 dark:border-slate-800 dark:text-slate-100">
          <span className="font-semibold text-slate-600 dark:text-slate-400">
            Genes by role <RuleLink id="BA-11" />
          </span>
          {figure.legend.map((entry) => (
            <span key={entry.role} className="inline-flex items-center gap-1.5">
              <RoleSwatch role={entry.role} />
              {entry.words} {entry.genes}
            </span>
          ))}
        </div>
      )}
    </section>
  );
};
