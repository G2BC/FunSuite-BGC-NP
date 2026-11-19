import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import type { SequenceGenesView } from '../../utils/sequenceGenes';
import { BAND_HEIGHT, markGlyph, MARK_LABEL_OFFSET, RULER_LABEL_Y, RULER_LINE_Y, canvasWidthAt, sequenceTrackLayout, zoomLevels, type GeneGroup } from '../../utils/sequenceTrack';
import { svgTextMetrics } from '../../utils/svgText';
import { useElementWidth } from '../../utils/useElementWidth';

type GenesView = Extract<SequenceGenesView, { state: 'genes' }>;

/**
 * The whole-sequence track of the dashboard's sequence section (T639; BGC Mining's page until the dashboards): every gene Gene Prediction kept on one axis from base 1 to the sequence's length, the BGCs as bands over it
 * (the whole-sequence BGC a dashed band worded as a unit of analysis, never a detection) and the Starship machinery marked under the genes. The geometry is
 * `utils/sequenceTrack.ts` (pure, tested); this file only draws it. The drawing is as wide as its box times the zoom, one unit a CSS px, inside a scrolling region, so the pan is the
 * browser's own scroll (pointer, touch, or the arrow keys of the focused region) and every text keeps its 12.33 px size. Nothing in the figure is a control: the `Genes` view (T803)
 * lists the same genes with the same values, and a hover shows a gene's words.
 */

const GENE_CLASS: Record<GeneGroup, string> = {
  bgc: 'fill-cyan-700 stroke-cyan-900 dark:fill-cyan-400 dark:stroke-cyan-200',
  whole: 'fill-slate-200 stroke-slate-600 dark:fill-slate-700 dark:stroke-slate-400',
  outside: 'fill-transparent stroke-slate-600 dark:stroke-slate-400',
};

const MARK_CLASS = 'fill-purple-700 stroke-purple-900 dark:fill-purple-300 dark:stroke-purple-100';
const MARK_OPEN_CLASS = 'fill-transparent stroke-purple-700 dark:stroke-purple-300';

const ZOOM_BUTTON =
  'inline-flex items-center gap-1.5 min-h-6 px-2.5 py-1 rounded-lg border border-slate-400 dark:border-slate-500 bg-white dark:bg-dark-900 text-xs font-semibold text-slate-900 dark:text-slate-100 hover:bg-slate-100 dark:hover:bg-dark-800 disabled:cursor-not-allowed disabled:text-slate-700 dark:disabled:text-slate-300 transition-colors cursor-pointer';

/** What each kind of shape is, drawn once beside the track; only the kinds the view has. */
const Legend: React.FC<{ view: GenesView }> = ({ view }) => {
  const groups = new Set(view.rows.map((row) => (row.bgcIds.length === 0 ? 'outside' : row.wholeSequenceOnly ? 'whole' : 'bgc')));
  const kinds = new Set(view.rows.flatMap((row) => row.marks.map((mark) => mark.kind)));
  const items: Array<{ key: string; swatch: React.ReactNode; words: string }> = [];
  const box = (className: string) => (
    <svg width="22" height="12" viewBox="0 0 22 12" aria-hidden="true" focusable="false">
      <path d="M 1 1 L 14 1 L 21 6 L 14 11 L 1 11 Z" className={className} strokeWidth={1.25} />
    </svg>
  );
  const glyph = (kind: 'captain' | 'component' | 'family_domain', className: string) => (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" focusable="false">
      <path d={markGlyph(kind, 6, 1)} className={className} strokeWidth={1.25} />
    </svg>
  );
  if (groups.has('bgc')) items.push({ key: 'bgc', swatch: box(GENE_CLASS.bgc), words: 'Gene in a BGC' });
  if (groups.has('outside')) items.push({ key: 'outside', swatch: box(GENE_CLASS.outside), words: 'Gene outside every BGC' });
  if (kinds.has('captain')) items.push({ key: 'captain', swatch: glyph('captain', MARK_CLASS), words: view.captainWords.Singular });
  if (kinds.has('component')) items.push({ key: 'component', swatch: glyph('component', MARK_CLASS), words: 'Starship component' });
  if (kinds.has('family_domain')) items.push({ key: 'family_domain', swatch: glyph('family_domain', MARK_OPEN_CLASS), words: 'Captain-family domain' });
  if (items.length < 2) return null;
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 list-none text-xs text-slate-700 dark:text-slate-300" data-testid="sequence-track-legend">
      {items.map((item) => (
        <li key={item.key} className="inline-flex items-center gap-1.5">
          {item.swatch}
          <span>{item.words}</span>
        </li>
      ))}
    </ul>
  );
};

export const SequenceTrack: React.FC<{ view: GenesView }> = ({ view }) => {
  const boxRef = useRef<HTMLDivElement>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);
  // the scroller's own width, less the 2 px of its border: at zoom 1 the drawing fills it and the region does not scroll
  const boxWidth = useElementWidth(boxRef);
  const innerWidth = boxWidth === null ? null : boxWidth - 2;
  const [zoom, setZoom] = useState(1);
  const centre = useRef<number | null>(null);
  const levels = zoomLevels(innerWidth ?? 980);
  const level = levels.includes(zoom) ? zoom : 1;
  const canvasWidth = canvasWidthAt(innerWidth, level);
  const geometry = useMemo(() => sequenceTrackLayout(view, canvasWidth, svgTextMetrics(1)), [view, canvasWidth]);
  const metrics = svgTextMetrics(1);

  const changeZoom = (next: number) => {
    const el = scrollerRef.current;
    if (el && el.scrollWidth > 0) centre.current = (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth;
    setZoom(next);
  };
  // after a zoom the view keeps the same place at its centre (scrolling is the browser's, so this is the one thing the figure sets)
  useLayoutEffect(() => {
    const el = scrollerRef.current;
    const kept = centre.current;
    if (!el || kept === null) return;
    centre.current = null;
    el.scrollLeft = Math.max(0, kept * el.scrollWidth - el.clientWidth / 2);
  }, [level, canvasWidth]);

  const index = levels.indexOf(level);
  const label = `${view.sequenceId === '' ? 'Sequence' : view.sequenceId}, ${view.length.toLocaleString('en-US')} bp: ${view.heading.replace(/^The sequence: /, '')}`;

  return (
    <div className="space-y-2" data-testid="sequence-track">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <Legend view={view} />
        <div role="group" aria-label="Track zoom" className="flex flex-wrap items-center gap-1.5">
          <button type="button" onClick={() => changeZoom(levels[index - 1])} disabled={index <= 0} aria-label="Zoom out" className={`${ZOOM_BUTTON} focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none`}>
            <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Zoom out</span>
          </button>
          <button type="button" onClick={() => changeZoom(levels[index + 1])} disabled={index < 0 || index >= levels.length - 1} aria-label="Zoom in" className={`${ZOOM_BUTTON} focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none`}>
            <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Zoom in</span>
          </button>
          <button type="button" onClick={() => changeZoom(1)} disabled={level === 1} aria-label="Fit the whole sequence" className={`${ZOOM_BUTTON} focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none`}>
            <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Fit</span>
          </button>
          <span data-testid="sequence-track-zoom" className="font-mono text-xs text-slate-700 dark:text-slate-300">
            ×{level}
          </span>
        </div>
      </div>
      <div ref={boxRef}>
        <div
          ref={scrollerRef}
          role="region"
          aria-label={`Track of ${label} (scrolls sideways when zoomed: use the arrow keys)`}
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <svg
            role="img"
            aria-label={label}
            width={geometry.width}
            height={geometry.height}
            viewBox={`0 0 ${geometry.width} ${geometry.height}`}
            className="block max-w-none"
            data-testid="sequence-track-svg"
          >
            <line x1={0} x2={geometry.width} y1={RULER_LINE_Y} y2={RULER_LINE_Y} strokeWidth={1} className="stroke-slate-500 dark:stroke-slate-400" />
            {geometry.ruler.ticks.map((tick) => (
              <g key={tick.pos}>
                <line x1={tick.x} x2={tick.x} y1={RULER_LINE_Y - 6} y2={RULER_LINE_Y} strokeWidth={1} className="stroke-slate-500 dark:stroke-slate-400" />
                {tick.box && (
                  <text x={tick.box.centre} y={RULER_LABEL_Y} textAnchor="middle" dominantBaseline="central" fontSize={metrics.fontSize} className="fill-slate-700 dark:fill-slate-300 font-mono">
                    {tick.label}
                  </text>
                )}
              </g>
            ))}

            {geometry.bandsY !== null &&
              geometry.bands.map((band) => (
                <g key={band.id} data-testid="sequence-track-band" data-whole={band.whole ? 'true' : 'false'}>
                  <rect
                    x={band.x1}
                    y={geometry.bandsY ?? 0}
                    width={band.x2 - band.x1}
                    height={BAND_HEIGHT}
                    rx={3}
                    strokeWidth={1.5}
                    strokeDasharray={band.whole ? '6 4' : undefined}
                    className={band.whole ? 'fill-slate-100 stroke-slate-600 dark:fill-dark-800 dark:stroke-slate-400' : 'fill-cyan-50 stroke-cyan-700 dark:fill-cyan-950 dark:stroke-cyan-400'}
                  >
                    <title>{band.title}</title>
                  </rect>
                  {band.text && (
                    <text
                      x={band.text.x}
                      y={(geometry.bandsY ?? 0) + BAND_HEIGHT / 2}
                      textAnchor={band.text.anchor}
                      dominantBaseline="central"
                      fontSize={metrics.fontSize}
                      className={band.whole ? 'fill-slate-900 dark:fill-slate-100 font-mono' : 'fill-cyan-950 dark:fill-cyan-100 font-mono'}
                    >
                      {band.text.value}
                    </text>
                  )}
                </g>
              ))}

            {geometry.genes.map((gene) => (
              <path key={gene.locusTag} d={gene.path} strokeWidth={1.25} strokeLinejoin="round" className={GENE_CLASS[gene.group]} data-testid="sequence-track-gene" data-group={gene.group}>
                <title>{gene.title}</title>
              </path>
            ))}

            {geometry.marksY !== null &&
              geometry.marks.map((mark) => (
                <g key={mark.locusTag} data-testid="sequence-track-mark" data-kind={mark.kind}>
                  <path d={markGlyph(mark.kind, mark.x, geometry.marksY ?? 0)} strokeWidth={1.25} className={mark.kind === 'family_domain' ? MARK_OPEN_CLASS : MARK_CLASS}>
                    <title>{mark.title}</title>
                  </path>
                  {mark.label && (
                    <text
                      x={mark.label.centre}
                      y={(geometry.marksY ?? 0) + MARK_LABEL_OFFSET + metrics.lineHeight / 2}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fontSize={metrics.fontSize}
                      className="fill-purple-900 dark:fill-purple-200 font-mono"
                    >
                      {mark.text}
                    </text>
                  )}
                </g>
              ))}
          </svg>
        </div>
      </div>
    </div>
  );
};
