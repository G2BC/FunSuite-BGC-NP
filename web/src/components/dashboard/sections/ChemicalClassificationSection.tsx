import React from 'react';
import type { ChemicalClassificationPanel, ChemicalClassificationView, ChamoisPanel, ChipsPanel, ClassesPanel, IciclePanel, ParentsPanel } from '../../../utils/chemicalClassificationDashboard';
import { DashboardSection } from '../DashboardSection';
import { panelRule } from './PanelRule';
import type { PanelItem } from '../Panel';
import { ChartScroller } from '../charts/ChartScroller';
import { Icicle } from '../charts/Icicle';
import { Lollipop } from '../charts/Lollipop';
import { RankedBars } from '../charts/RankedBars';
import { FactRows } from './SectionParts';

/** ClassyFire's substituents as a cloud of chips, each with how many structures carry it. */
const Chips: React.FC<{ panel: ChipsPanel }> = ({ panel }) => (
  <ul aria-label="ClassyFire's substituents" className="m-0 flex list-none flex-wrap gap-1.5 p-0">
    {panel.chips.map((chip) => (
      <li key={chip.name} className="inline-flex items-center gap-1.5 rounded-xl border border-pink-700 px-2 py-0.5 text-caption text-slate-900 dark:border-pink-400 dark:text-slate-100">
        {chip.name}
        <b className="font-semibold">{chip.count}</b>
      </li>
    ))}
  </ul>
);

/** The body of a panel the Starship and the genome share; the three panels only a genome has are `genome/GenomeChemicalClassificationSection.tsx`'s. */
export function chemicalClassificationBody(panel: ChemicalClassificationPanel): React.ReactNode {
  switch (panel.kind) {
    case 'icicle': {
      const { name, paths, tone } = panel as IciclePanel;
      // a column of an icicle needs room for the names of its blocks: a narrow panel scrolls the figure inside its own labelled region
      const levels = Math.max(...paths.map((path) => path.length));
      return (
        <ChartScroller label={`${name} (scrolls sideways on a narrow screen)`}>
          <div style={{ minWidth: `${levels * 7}rem` }}>
            <Icicle name={name} paths={paths} tone={tone} />
          </div>
        </ChartScroller>
      );
    }
    case 'chips':
      return <Chips panel={panel as ChipsPanel} />;
    case 'parents':
      return <RankedBars name="ClassyFire's alternative parents" rows={(panel as ParentsPanel).rows.map((row) => ({ key: row.key, label: row.name, count: row.count }))} />;
    case 'chamois':
      return <Lollipop name={panel.title} rows={(panel as ChamoisPanel).rows.map((row) => ({ key: row.name, name: row.name, value: row.probability, counts: row.counts }))} floor={(panel as ChamoisPanel).floor} />;
    case 'classes':
      return <FactRows label="Classes of the cluster" rows={(panel as ClassesPanel).rows.map((row) => ({ label: row.label, value: row.value }))} />;
    default:
      return null;
  }
}

/** A panel of the section as the section frame places it: its title, unit, rule and span, and its body. */
export function chemicalClassificationItem(panel: ChemicalClassificationPanel, body: React.ReactNode = chemicalClassificationBody(panel)): PanelItem {
  return { key: panel.key, title: panel.title, unit: panel.unit === '' ? undefined : panel.unit, rule: panelRule(panel.rule), span: panel.span, body };
}

/** The panels of section 6 as the section frame places them. */
export function chemicalClassificationItems(view: ChemicalClassificationView): PanelItem[] {
  return view.panels.map((panel) => chemicalClassificationItem(panel));
}

/**
 * Section 6 of the Starship dashboard, Chemical Classification (T802; the function `chemical_classification` of `docs/redesign/tools/build_sections.py`): the NP-Classifier and ClassyFire
 * hierarchies of the structures of record, ClassyFire's substituents and alternative parents, the CHAMOIS classes of the cluster and the classes of the cluster. Each panel is drawn only when the
 * result has records for it.
 */
export const ChemicalClassificationSection: React.FC<{ view: ChemicalClassificationView | null; empty?: string }> = ({ view, empty }) => {
  if (view === null || (view.panels.length === 0 && empty === undefined)) return null;
  return <DashboardSection section="chemical-classification" figures={view.figures} panels={chemicalClassificationItems(view)} empty={empty} />;
};

/** The one line a genome with clusters says when no structure or cluster has a class on record. */
export const CHEMICAL_CLASSIFICATION_EMPTY = 'No class is recorded for this sample.';
