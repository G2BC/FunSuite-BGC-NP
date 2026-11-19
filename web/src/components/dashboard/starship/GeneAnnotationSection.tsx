import React from 'react';
import { RuleLink } from '../../common/RuleLink';
import { barWidth, formatCount, percentWords } from '../../../utils/chartGeometry';
import { levelByRole, localizationTally, namingTally, flagTally, proteinClasses, reviewFlagWords, roleTally } from '../../../utils/dashboardGenes';
import type { GeneAnnotationView, GoView } from '../../../utils/starshipDashboard';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from '../../../utils/colorScales';
import { roleWords } from '../../../utils/dashboardGenes';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { ChartKeys } from '../charts/ChartKeys';
import { Donut } from '../charts/Donut';
import { FamilyRows } from '../charts/FamilyRows';
import { RankedBars } from '../charts/RankedBars';
import { Rings } from '../charts/Rings';
import { StackedBars } from '../charts/StackedBars';
import { RoleSwatch } from './RoleSwatch';

const roleTone = (role: string | null): string | undefined => (role === null ? undefined : (ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK).bg);

/** The evidence levels, each in the colour of its step on the scale (the strongest the most contrasting with its card in each theme). */
const LEVEL_TONES: Readonly<Record<string, string>> = { E1: 'var(--dv-lv-1)', E2: 'var(--dv-lv-2)', E3: 'var(--dv-lv-3)', E4: 'var(--dv-lv-4)', E5: 'var(--dv-lv-5)' };
const LEVEL_WORDS: Readonly<Record<string, string>> = { E1: 'E1', E2: 'E2', E3: 'E3', E4: 'E4', E5: 'E5' };

/** DeepLoc's ten places, each a colour of its own (a ring is named by its place in the list beside it, never by colour alone). */
const PLACE_TONES: Readonly<Record<string, string>> = {
  Cytoplasm: '#64748b',
  Nucleus: '#6366f1',
  Extracellular: '#f59e0b',
  'Endoplasmic reticulum': '#10b981',
  'Cell membrane': '#ec4899',
  Mitochondrion: '#ef4444',
  'Lysosome/Vacuole': '#8b5cf6',
  'Golgi apparatus': '#14b8a6',
  Peroxisome: '#84cc16',
  Plastid: '#a3a3a3',
};

const FLAG_TONE = '#d97706';

/** The genes of a term of the GO slim, in the cluster and outside it, one block for each aspect of the Gene Ontology. */
const GoTerms: React.FC<{ go: GoView }> = ({ go }) => {
  const tones: Record<string, string> = go.split ? { cluster: 'var(--dv-bar)', rest: 'var(--dv-tone-3)' } : { rest: 'var(--dv-bar)' };
  const words: Record<string, string> = go.split ? { cluster: 'In the cluster', rest: 'Elsewhere on the element' } : { rest: 'Genes' };
  return (
    <div>
      <div className="grid gap-x-8 gap-y-4 min-[1100px]:grid-cols-3">
        {go.blocks.map((block) => (
          <div key={block.namespace}>
            <h4 className="mb-1 mt-0 text-caption font-semibold text-slate-600 dark:text-slate-400">
              {block.words}
              {block.of !== null ? `: the ${block.rows.length} most frequent of ${block.of}` : ''}
            </h4>
            <FamilyRows
              name={`Genes by GO slim term, ${block.words.toLowerCase()}`}
              rows={block.rows.map((row) => ({ key: row.id, id: row.id, description: row.name, parts: (go.split ? { cluster: row.cluster, rest: row.rest } : { rest: row.rest }) as Record<string, number> }))}
              tones={tones}
              words={words}
              legend={false}
            />
          </div>
        ))}
      </div>
      {go.split && <ChartKeys keys={Object.keys(tones).map((key) => ({ label: words[key], tone: tones[key] }))} label="Key: genes by GO slim term" />}
    </div>
  );
};

/** The share of the proteins each annotator gave at least one evidence row: one line for each annotator, in three columns where the panel is wide. */
const Coverage: React.FC<{ rows: GeneAnnotationView['coverage'] }> = ({ rows }) => (
  <ul aria-label="Share of the proteins each annotator gave at least one evidence row" className="m-0 list-none p-0 [column-gap:28px] [columns:3_280px]">
    {rows.map((row) => (
      <li key={row.annotator} title={`${row.tool}${row.version === null ? '' : ` ${row.version}`}: ${formatCount(row.withRows)} of ${formatCount(row.searched)} proteins`} className="grid break-inside-avoid grid-cols-[172px_minmax(0,1fr)_40px] items-center gap-2 py-0.5 text-caption">
        <span className="overflow-hidden text-ellipsis whitespace-nowrap font-mono text-slate-900 dark:text-slate-100">{row.annotator}</span>
        <span aria-hidden="true" className="dv-edge h-2 overflow-hidden rounded bg-slate-100 dark:bg-dark-800">
          {row.withRows > 0 && <i className="block h-full" style={{ width: `${barWidth(row.withRows, row.searched, 0)}%`, background: 'var(--dv-bar)' }} />}
        </span>
        <b className="text-right font-semibold text-slate-900 dark:text-slate-100">{percentWords(row.withRows, row.searched)}</b>
      </li>
    ))}
  </ul>
);

/**
 * Section 2 of the Starship dashboard, Gene Annotation (T801; the function `gene_annotation` of `docs/redesign/tools/build_sections.py`): what the genes of the element are. Heading figures: the
 * genes, those with an assigned role, at level E1 or E2, with a product name, with an EC number, the transporters and the regulation genes. Panels, in this order: role, evidence level by role,
 * protein class (the 12 most frequent), localization, where a product name comes from, review flags, GO terms and annotator coverage. A panel is drawn only when the result has records for it:
 * a result with no GO block draws no GO panel, and a figure that no gene has a value for is not drawn. `extra` are the panels a Starship with no detected cluster draws here that a Starship with
 * one draws in the BGC Annotation section (the catalytic integrity and the families of the genes).
 */
export const GeneAnnotationSection: React.FC<{ view: GeneAnnotationView | null; extra?: readonly PanelItem[] }> = ({ view, extra = [] }) => {
  if (view === null) return null;
  const { genes, figures, go, coverage } = view;
  const roles = roleTally(genes);
  const roleCount = roles.reduce((sum, [, n]) => sum + n, 0);
  const classes = proteinClasses(genes);
  const places = localizationTally(genes);
  const naming = namingTally(genes);
  const flags = flagTally(genes);
  const panels: (PanelItem | false)[] = [
    roles.length > 0 && {
      title: 'Role',
      unit: 'genes',
      rule: <RuleLink id="BA-11" />,
      span: 4,
      body: (
        <Donut
          name="Genes by role"
          parts={roles.map(([role, n]) => ({ key: role, label: (<span className="inline-flex items-baseline gap-1.5"><RoleSwatch role={role} />{roleWords(role)}</span>), plain: roleWords(role), count: n, tone: (ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK).bg }))}
          centre={formatCount(roleCount)}
          centreLabel="genes"
        />
      ),
    },
    roles.length > 0 && {
      title: 'Evidence level by role',
      unit: 'genes',
      rule: <RuleLink id="BA-5" />,
      span: 4,
      body: (
        <StackedBars
          name="Evidence level by role"
          rows={levelByRole(genes).map((row) => ({ key: row.role, label: (<span className="inline-flex items-baseline gap-1.5"><RoleSwatch role={row.role} />{roleWords(row.role)}</span>), parts: row.levels }))}
          tones={LEVEL_TONES}
          words={LEVEL_WORDS}
        />
      ),
    },
    classes.rows.length > 0 && {
      title: 'Protein class',
      unit: `the ${classes.rows.length} most frequent of ${classes.of}; colour is the role`,
      span: 4,
      body: <RankedBars name="Genes by protein class; the bar takes the colour of the role the class gives" rows={classes.rows.map((row) => ({ key: row.classId, label: row.word, count: row.genes, tone: roleTone(row.role) }))} />,
    },
    places.length > 0 && {
      title: 'Localization',
      unit: 'genes (DeepLoc)',
      span: 4,
      body: <Rings name="Genes by predicted localization" parts={places.map(([place, n]) => ({ key: place, label: place, count: n, tone: PLACE_TONES[place] ?? '#94a3b8' }))} />,
    },
    naming.length > 0 && {
      title: 'Where a product name comes from',
      unit: 'genes, in the order of the naming rules',
      rule: <RuleLink id="BA-24" />,
      span: 4,
      body: <RankedBars name="Genes by the source of their product name" rows={naming.map((row) => ({ key: row.source, label: row.words, count: row.genes, tone: row.source === 'none' || row.source === 'input_annotation' ? '#94a3b8' : undefined }))} />,
    },
    flags.length > 0 && {
      title: 'Review flags',
      unit: 'genes carrying the flag',
      rule: <RuleLink id="BA-29" />,
      span: 4,
      body: <RankedBars name="Genes that carry a review flag" rows={flags.map(([flag, n]) => ({ key: flag, label: reviewFlagWords(flag), count: n, tone: FLAG_TONE }))} />,
    },
    ...extra,
    go !== null && { title: 'GO terms', unit: go.unit, rule: <RuleLink id="BA-23" />, span: 12, body: <GoTerms go={go} /> },
    coverage.length > 0 && { title: 'Annotator coverage', unit: 'share of the proteins each annotator gave at least one evidence row', span: 12, body: <Coverage rows={coverage} /> },
  ];
  return (
    <DashboardSection
      section="gene-annotation"
      figures={[
        { value: figures.genes, label: 'genes' },
        { value: figures.withRole, label: 'with an assigned role' },
        { value: figures.atE1OrE2, label: 'at level E1 or E2' },
        { value: figures.named, label: 'with a product name' },
        { value: figures.withEc, label: 'with an EC number' },
        { value: figures.transporters, label: 'transporters' },
        { value: figures.regulation, label: 'regulation genes' },
      ]}
      panels={panels}
    />
  );
};
