import React from 'react';
import { BgcMapCaveat } from '../../common/BgcMapCaveat';
import { CompoundMark } from '../../common/CompoundMark';
import { compoundMarks } from '../../../utils/compoundMarks';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import type { AnalogsPanel, BgcMapPanel, ChemicalStructuresPanel, ChemicalStructuresView, HintsPanel, RoutesPanel, StructureCardView, StructuresPanel, SubstratesPanel } from '../../../utils/chemicalStructuresDashboard';
import { bgcLinkProps } from '../../../utils/openBgc';
import { structureImageSrc } from '../../../utils/structureSvg';
import { DashboardSection } from '../DashboardSection';
import { BgcAnnotationBody } from './BgcAnnotationSection';
import { panelRule } from './PanelRule';
import type { PanelItem } from '../Panel';
import { ChartScroller } from '../charts/ChartScroller';
import { CompoundLegend } from '../charts/CompoundLegend';
import { Donut } from '../charts/Donut';
import { RankedBars } from '../charts/RankedBars';
import { SubHeading } from './SectionParts';

/** A drawing of the pipeline (PIKAChU's or RAIChU's) as an image: never injected markup, inverted in the dark theme with the structure canvas. */
export const Drawing: React.FC<{ markup: string; alt: string; maxHeight?: number }> = ({ markup, alt, maxHeight = 170 }) => (
  <img src={structureImageSrc(markup)} alt={alt} draggable={false} style={{ maxHeight }} className="block h-auto w-auto max-w-full object-contain dark:filter dark:invert dark:hue-rotate-180" />
);

/** More cards than this and each is narrower (a genome's twelve structures lie six to a row at 1280 px). */
const MANY_CARDS = 6;

const Cards: React.FC<{ panel: StructuresPanel; marks: readonly CompoundMarkSpec[]; kinds: Parameters<typeof compoundMarks>[0] }> = ({ panel, marks, kinds }) => (
  <div>
    <ul
      aria-label="Structures of record"
      className={`m-0 grid list-none gap-2.5 p-0 ${panel.cards.length > MANY_CARDS ? 'grid-cols-[repeat(auto-fill,minmax(11.5rem,1fr))]' : 'grid-cols-[repeat(auto-fill,minmax(13.5rem,1fr))]'}`}
    >
      {panel.cards.map((card: StructureCardView, k) => {
        const mark = marks[k];
        const link = bgcLinkProps(card.clusterId, 'structure');
        return (
          <li key={card.key} className="min-w-0">
            <a
              href={link.href}
              onClick={link.onClick}
              className="flex h-full flex-col rounded-lg border border-slate-200 border-t-[3px] bg-white p-2 text-xs text-slate-900 no-underline hover:border-slate-500 dark:border-slate-800 dark:bg-dark-900 dark:text-slate-100 dark:hover:border-slate-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              style={{ borderTopColor: mark.tone }}
            >
              <span className="flex h-[190px] items-center justify-center">
                {card.drawing !== null ? <Drawing markup={card.drawing} alt={card.alt} /> : <span className="text-caption text-slate-600 dark:text-slate-400">{card.drawingNote}</span>}
              </span>
              <span className="mt-1 inline-flex items-start gap-1.5 text-sm font-semibold [overflow-wrap:anywhere]">
                <span className="mt-1 flex-none">
                  <CompoundMark spec={mark} />
                </span>
                {card.name}
              </span>
              {card.facts !== '' && <span className="font-mono text-caption text-slate-600 dark:text-slate-400">{card.facts}</span>}
              <span className="text-caption text-slate-600 dark:text-slate-400">{card.source}</span>
            </a>
          </li>
        );
      })}
    </ul>
    <CompoundLegend names={panel.cards.map((card) => card.name)} marks={marks} kinds={kinds} label="What the colour of a card says" />
  </div>
);

const Routes: React.FC<{ panel: RoutesPanel }> = ({ panel }) => (
  <Donut name="Clusters by structure route" parts={panel.parts.map((part) => ({ key: part.key, label: part.word, plain: part.word, count: part.count, tone: part.tone }))} centre={panel.total.toLocaleString('en-US')} centreLabel="clusters" />
);

const Substrates: React.FC<{ panel: SubstratesPanel }> = ({ panel }) => {
  if (panel.table !== null) {
    const { tools, rows } = panel.table;
    return (
      <ChartScroller label="A-domain substrate calls">
        <table className="w-full border-collapse text-xs">
          <caption className="sr-only">The substrate each predictor called for each A domain</caption>
          <thead>
            <tr>
              <th scope="col" className="pb-1 pr-3 text-left font-medium text-slate-900 dark:text-slate-100">
                A domain
              </th>
              {tools.map((tool) => (
                <th key={tool.id} scope="col" className="pb-1 pr-3 text-left font-medium text-slate-900 dark:text-slate-100">
                  {tool.word}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} className="border-t border-slate-200 dark:border-slate-800">
                <th scope="row" className="py-0.5 pr-3 text-left font-normal text-slate-900 dark:text-slate-100">
                  <span className="font-mono">{row.cluster}</span> <span className="font-mono text-slate-600 dark:text-slate-400">{row.locus}</span>
                </th>
                {tools.map((tool) => (
                  <td key={tool.id} className="py-0.5 pr-3 text-slate-900 dark:text-slate-100">
                    {row.calls[tool.id] ?? ''}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ChartScroller>
    );
  }
  if (panel.bars === null) return null;
  return (
    <div>
      <RankedBars name="A domains by the number of predictors that called them" rows={panel.bars.predictors.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: '#b45309' }))} />
      <SubHeading>Substrates of the first call</SubHeading>
      <RankedBars name="A domains by the substrate of their first call" rows={panel.bars.substrates.map((row) => ({ key: row.key, label: row.label, count: row.count }))} />
    </div>
  );
};

const BgcMap: React.FC<{ panel: BgcMapPanel }> = ({ panel }) => (
  <div>
    <RankedBars name="BGC-MAP match score of each predicted scaffold" rows={panel.rows.map((row) => ({ key: row.key, label: <span className="font-mono">{row.label}</span>, count: row.score, tone: '#b45309' }))} />
    <BgcMapCaveat className="mt-2" />
  </div>
);

const Analogs: React.FC<{ panel: AnalogsPanel }> = ({ panel }) => (
  <div>
    {panel.groups.map((group) => (
      <div key={group.key}>
        <SubHeading>{group.words}</SubHeading>
        <RankedBars
          name={`Similarity of the named similar clusters, ${group.words}`}
          rows={group.rows.map((row) => ({
            key: row.key,
            label: (
              <>
                {row.cluster !== null && <span className="mr-1.5 font-mono text-slate-600 dark:text-slate-400">{row.cluster}</span>}
                <span className="font-mono">{row.accession}</span>
              </>
            ),
            count: row.value,
            tone: group.tone,
            title: row.words,
          }))}
        />
      </div>
    ))}
  </div>
);

const Hints: React.FC<{ panel: HintsPanel }> = ({ panel }) => (
  <ul aria-label="antiSMASH's core structures" className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-2.5 p-0">
    {panel.cards.map((card) => (
      <li key={card.key} className="flex min-w-0 flex-col rounded-lg border border-slate-200 p-2 text-xs dark:border-slate-800">
        <span className="flex h-[130px] items-center justify-center">
          <Drawing markup={card.drawing} alt={card.alt} maxHeight={120} />
        </span>
        <span className="font-mono text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{card.polymer}</span>
        <span className="text-caption text-slate-600 dark:text-slate-400">
          {card.clusters.slice(0, 4).join(', ')}
          {card.clusters.length > 4 ? ` +${card.clusters.length - 4}` : ''}
        </span>
      </li>
    ))}
  </ul>
);

function body(panel: ChemicalStructuresPanel, marks: readonly CompoundMarkSpec[], kinds: ChemicalStructuresView['kinds']): React.ReactNode {
  switch (panel.kind) {
    case 'structures':
      return <Cards panel={panel} marks={marks} kinds={kinds} />;
    case 'routes':
      return <Routes panel={panel} />;
    case 'substrates':
      return <Substrates panel={panel} />;
    case 'bgcmap':
      return <BgcMap panel={panel} />;
    case 'analogs':
      return <Analogs panel={panel} />;
    case 'domains':
      return <BgcAnnotationBody panel={panel} />;
    case 'hints':
      return <Hints panel={panel} />;
  }
}

/** The panels of section 5 as the section frame places them. */
export function chemicalStructuresItems(view: ChemicalStructuresView): PanelItem[] {
  const marks = compoundMarks(view.kinds);
  return view.panels.map((panel) => ({ key: panel.key, title: panel.title, unit: panel.unit === '' ? undefined : panel.unit, rule: panelRule(panel.rule), span: panel.span, body: body(panel, marks, view.kinds) }));
}

/**
 * Section 5 of the Starship dashboard, Chemical Structures (T802; the function `chemical_structures` of `docs/redesign/tools/build_sections.py`): the structures of record (the pipeline's own
 * drawings, shown as images), the structure route for more than one cluster, the A-domain substrates, BGC-MAP's match score, the closest characterized clusters by source and antiSMASH's core
 * structures. Each panel is drawn only when the result has records for it; a Starship with none has no section, a genome (`empty`) says so in one line.
 */
export const ChemicalStructuresSection: React.FC<{ view: ChemicalStructuresView | null; empty?: string }> = ({ view, empty }) => {
  if (view === null || (view.panels.length === 0 && empty === undefined)) return null;
  return <DashboardSection section="chemical-structures" figures={view.figures} panels={chemicalStructuresItems(view)} empty={empty} />;
};

/** The one line a genome with clusters says when none has a structure, a core enzyme or a structure hint on record. */
export const CHEMICAL_STRUCTURES_EMPTY = 'No structure, core enzyme or structure hint is recorded for this sample.';
