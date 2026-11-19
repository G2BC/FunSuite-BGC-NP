import React, { useEffect, useMemo, useRef } from 'react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { SELECTED_GENE_STROKE_PX } from '../../utils/selectedStroke';
import { geneStripView, SHOW_FULL_TRACK_WORDS, stripCanvasWidth, STRIP_MID_Y, STRIP_NO_GENES_TEXT } from '../../utils/geneStrip';
import { useElementWidth } from '../../utils/useElementWidth';
import { TrackToggle } from './TrackToggle';

/**
 * The classes of a gene's shape. A role's colour is an attribute (the palette's hue, the same in both themes); a class beats an attribute, so the two cues that need a theme pair are classes: the
 * outline of an unknown gene (a surface fill and a slate stroke, dashed by its attribute) and the heavy outline of the gene the page has selected.
 */
function polygonClass(open: boolean, selected: boolean): string | undefined {
  const fill = open ? 'fill-white dark:fill-dark-900' : '';
  const stroke = selected ? 'stroke-slate-900 dark:stroke-white' : open ? 'stroke-slate-500 dark:stroke-slate-400' : '';
  return [fill, stroke].filter((part) => part !== '').join(' ') || undefined;
}

/**
 * The one-row gene strip a cluster page opens on (T798, mock-ups `a1`, `a6` and `b1`): every gene of the cluster on one axis, to scale, coloured by the role the page shows, with a legend of the roles
 * and their counts and the button that opens the full three-track figure. `utils/geneStrip.ts` holds the geometry and the words (pure, tested); this file only draws them. The drawing is as wide as
 * its box, so one unit is one CSS px at every width. Nothing in the figure is a control: the BGC Annotate view lists the same genes in a table, a hover says a gene's words, and the gene the page has
 * selected has the heavy outline. A cluster with no gene record says so and keeps the button, because the full track also holds the tool evidence.
 */
export const ClusterGeneStrip: React.FC<{
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  /** The address of the place with the full track chosen (`track=full`), and the note that the person asked for it. */
  showFullHref: string;
  onShowFull: (event: React.MouseEvent<HTMLAnchorElement>) => void;
  /** The strip is shown by the person's own click on the full track's `Show the one-row strip`: the focus returns to its button, which that click removed. */
  focusButtonOnMount?: boolean;
}> = ({ bgc, selectedGene, showFullHref, onShowFull, focusButtonOnMount = false }) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const buttonRef = useRef<HTMLAnchorElement>(null);
  const boxWidth = useElementWidth(svgRef);
  const view = useMemo(() => geneStripView(bgc, selectedGene?.locus_tag ?? null, stripCanvasWidth(boxWidth)), [bgc, selectedGene?.locus_tag, boxWidth]);
  useEffect(() => {
    if (focusButtonOnMount) buttonRef.current?.focus();
  }, [focusButtonOnMount]);

  const button = (
    <TrackToggle ref={buttonRef} expanded={false} href={showFullHref} onToggle={onShowFull} testId="show-full-track">
      {SHOW_FULL_TRACK_WORDS}
    </TrackToggle>
  );

  if (view === null) {
    return (
      <section aria-label={`Genes of ${bgc.consolidated_id}`} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 px-3 py-2" data-testid="cluster-gene-strip">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-slate-600 dark:text-slate-400">
          <span data-testid="cluster-gene-strip-none">{STRIP_NO_GENES_TEXT}</span>
          {button}
        </div>
      </section>
    );
  }

  return (
    <section aria-label={`Genes of ${bgc.consolidated_id}`} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 px-3 pt-2 pb-1.5" data-testid="cluster-gene-strip">
      <div className="flex justify-between gap-3 text-caption text-slate-600 dark:text-slate-400">
        <span className="min-w-0 font-mono [overflow-wrap:anywhere]">{view.axisStart}</span>
        <span className="min-w-0 text-center [overflow-wrap:anywhere]" data-testid="cluster-gene-strip-caption">
          {view.caption}
        </span>
        <span className="min-w-0 font-mono [overflow-wrap:anywhere]">{view.axisEnd}</span>
      </div>
      <svg
        ref={svgRef}
        role="img"
        aria-label={view.ariaLabel}
        width="100%"
        height={view.height}
        viewBox={`0 0 ${view.width} ${view.height}`}
        className="block w-full"
        data-testid="cluster-gene-strip-svg"
      >
        <line x1={0} x2={view.width} y1={STRIP_MID_Y} y2={STRIP_MID_Y} strokeWidth={1} vectorEffect="non-scaling-stroke" className="stroke-slate-500 dark:stroke-slate-400" />
        {view.shapes.map((shape) => (
          <polygon
            key={shape.locusTag}
            points={shape.points}
            data-locus-tag={shape.locusTag}
            vectorEffect="non-scaling-stroke"
            paintOrder="stroke"
            strokeLinejoin="round"
            fill={shape.open ? undefined : shape.fill}
            stroke={shape.open ? undefined : shape.stroke}
            strokeDasharray={shape.open && !shape.selected ? '3 2' : undefined}
            strokeWidth={shape.selected ? SELECTED_GENE_STROKE_PX : 1}
            className={polygonClass(shape.open, shape.selected)}
          >
            <title>{shape.title}</title>
          </polygon>
        ))}
      </svg>
      <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-slate-600 dark:text-slate-400" data-testid="cluster-gene-strip-legend">
        {view.legend.map((entry) => (
          <span key={entry.key} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={`inline-block h-2.5 w-2.5 shrink-0 rounded-sm border-[1.5px] ${entry.open ? 'border-dashed border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900' : ''}`}
              style={entry.open ? undefined : { backgroundColor: entry.fill, borderColor: entry.stroke }}
            />
            {entry.label} {entry.count}
          </span>
        ))}
        {button}
      </div>
    </section>
  );
};
