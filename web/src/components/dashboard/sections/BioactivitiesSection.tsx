import React from 'react';
import { compoundMarks } from '../../../utils/compoundMarks';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import type { BioactivitiesPanel, BioactivitiesView, BulletsPanel, FingerprintPanel, MatrixPanel, RadarPanel, StripsPanel, ToxPanel } from '../../../utils/bioactivitiesDashboard';
import { DashboardSection } from '../DashboardSection';
import { panelRule } from './PanelRule';
import type { PanelItem } from '../Panel';
import { Bullets } from '../charts/Bullets';
import { CompoundLegend } from '../charts/CompoundLegend';
import { DeepPkStrips } from '../charts/DeepPkStrips';
import { CallKeys, Fingerprint } from '../charts/Fingerprint';
import { PropertyMatrix } from '../charts/PropertyMatrix';
import { Radar } from '../charts/Radar';
import { StackedBars } from '../charts/StackedBars';
import { CompoundMark } from '../../common/CompoundMark';

interface Context {
  names: readonly string[];
  marks: readonly CompoundMarkSpec[];
  kinds: BioactivitiesView['compounds'][number]['kind'][];
}

/** A compound's name beside its mark, for the label of a row of a chart. */
const Named: React.FC<{ context: Context; index: number }> = ({ context, index }) => (
  <span className="inline-flex max-w-full items-center gap-1.5">
    <CompoundMark spec={context.marks[index]} />
    <span className="[overflow-wrap:anywhere]">{context.names[index]}</span>
  </span>
);

const Drugs: React.FC<{ panel: RadarPanel; context: Context }> = ({ panel, context }) => (
  <div>
    <Radar name="Percentile among approved drugs" axes={panel.axes} polygons={panel.polygons.map((polygon) => ({ key: String(polygon.index), name: context.names[polygon.index], values: polygon.values, mark: context.marks[polygon.index] }))} />
    <CompoundLegend names={context.names} marks={context.marks} kinds={context.kinds} only={panel.polygons.map((polygon) => polygon.index)} />
  </div>
);

const Properties: React.FC<{ panel: BulletsPanel; context: Context }> = ({ panel, context }) => (
  <div>
    <Bullets name="Physicochemical properties of each structure" rows={panel.rows} names={context.names} marks={context.marks} />
    {panel.violations.length > 0 && (
      <p className="mb-0 mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs text-slate-900 dark:text-slate-100">
        Rule-of-five violations
        {panel.violations.map((violation) => (
          <span key={violation.index} className="inline-flex items-center gap-1" title={context.names[violation.index]}>
            <CompoundMark spec={context.marks[violation.index]} />
            <b className="font-semibold">{violation.count}</b>
          </span>
        ))}
      </p>
    )}
    <CompoundLegend names={context.names} marks={context.marks} kinds={context.kinds} only={panel.rows[0]?.marks.map((mark) => mark.index)} />
  </div>
);

const Matrix: React.FC<{ panel: MatrixPanel; context: Context }> = ({ panel, context }) => (
  <div>
    <PropertyMatrix
      caption="Physicochemical properties of each structure"
      columns={panel.columns}
      rows={panel.rows.map((row) => ({ key: String(row.index), name: context.names[row.index], mark: context.marks[row.index], cells: row.cells }))}
    />
    <CompoundLegend names={context.names} marks={context.marks} kinds={context.kinds} />
  </div>
);

const Tox: React.FC<{ panel: ToxPanel; context: Context }> = ({ panel, context }) => (
  <div>
    <StackedBars
      name="Toxicity endpoints called toxic and safe"
      rows={panel.rows.map((row) => ({ key: String(row.index), label: <Named context={context} index={row.index} />, parts: { Toxic: row.toxic, Safe: row.safe } }))}
      tones={{ Toxic: '#dc2626', Safe: '#10b981' }}
      words={{ Toxic: 'Toxic', Safe: 'Safe' }}
      columns={panel.columns}
    />
  </div>
);

const Table: React.FC<{ panel: FingerprintPanel; context: Context }> = ({ panel, context }) => (
  <div>
    <Fingerprint
      caption={panel.caption}
      groups={panel.groups}
      narrow={panel.narrow}
      rows={panel.rows.map((row) => ({
        key: String(row.index),
        name: context.names[row.index],
        mark: context.marks[row.index],
        cells: Object.fromEntries(Object.entries(row.cells).map(([key, cell]) => [key, cell === null ? null : { shade: cell.shade, text: cell.text, call: cell.call, title: cell.title }])),
      }))}
    />
    {panel.variant === 'calls' && <CallKeys />}
    {panel.restNote !== null && <p className="mb-0 mt-2 text-caption text-slate-600 dark:text-slate-400">{panel.restNote}</p>}
    {panel.variant === 'drugs' && <CompoundLegend names={context.names} marks={context.marks} kinds={context.kinds} only={panel.rows.map((row) => row.index)} />}
  </div>
);

const Strips: React.FC<{ panel: StripsPanel; context: Context }> = ({ panel, context }) => (
  <div className="space-y-3">
    <CompoundLegend names={context.names} marks={context.marks} kinds={context.kinds} only={panel.answered} />
    <DeepPkStrips groups={panel.groups} names={context.names} marks={context.marks} />
  </div>
);

function body(panel: BioactivitiesPanel, context: Context): React.ReactNode {
  switch (panel.kind) {
    case 'radar':
      return <Drugs panel={panel} context={context} />;
    case 'bullets':
      return <Properties panel={panel} context={context} />;
    case 'matrix':
      return <Matrix panel={panel} context={context} />;
    case 'tox':
      return <Tox panel={panel} context={context} />;
    case 'fingerprint':
      return <Table panel={panel} context={context} />;
    case 'strips':
      return <Strips panel={panel} context={context} />;
  }
}

/** The panels of section 7 as the section frame places them. */
export function bioactivitiesItems(view: BioactivitiesView): PanelItem[] {
  const kinds = view.compounds.map((compound) => compound.kind);
  const context: Context = { names: view.compounds.map((compound) => compound.name), marks: compoundMarks(kinds), kinds };
  return view.panels.map((panel) => ({ key: panel.key, title: panel.title, unit: panel.unit === '' ? undefined : panel.unit, rule: panelRule(panel.rule), span: panel.span, body: body(panel, context) }));
}

/**
 * Section 7 of the Starship dashboard, Bioactivities, Pharmacokinetics and ADMET (T802; the function `bioactivities` of `docs/redesign/tools/build_sections.py`): each structure of record against the
 * approved drugs (a radar), its physicochemical properties against the rule of five, its toxicity calls, ADMET-AI's percentile for each endpoint, Deep-PK's calls and its measured values, one strip
 * for each endpoint with one mark for each compound. Each panel is drawn only when a tool answered for some compound.
 */
export const BioactivitiesSection: React.FC<{ view: BioactivitiesView | null; empty?: string }> = ({ view, empty }) => {
  if (view === null || (view.panels.length === 0 && empty === undefined)) return null;
  return <DashboardSection section="bioactivities" figures={view.figures} panels={bioactivitiesItems(view)} empty={empty} />;
};

/** The one line a genome with clusters says when none has a structure to profile. */
export const BIOACTIVITIES_EMPTY = 'No cluster of this sample has a structure, so no property, pharmacokinetic or toxicity prediction was asked for.';
