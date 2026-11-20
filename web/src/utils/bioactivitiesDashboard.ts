/**
 * Section 7 of a dashboard, Bioactivities, Pharmacokinetics and ADMET (T802; `docs/redesign/proposal.md` section 6.18, the function `bioactivities` of `docs/redesign/tools/build_sections.py`): what the
 * tools predict of each structure of record, side by side. Against the approved drugs (a radar of ADMET-AI's percentiles), the physicochemical properties against the limits of the rule of five,
 * the toxicity calls, ADMET-AI's percentile for each of its endpoints, Deep-PK's calls and Deep-PK's measured values, one strip for each endpoint with one mark for each compound.
 *
 * One view model, `bioactivitiesView`, over `curatedProfile.ts` `compoundMeasures` (the numbers of every compound) and the scale of `utils/stripScale.ts`. Every number is the tool's own: a
 * percentile is ADMET-AI's among DrugBank's approved drugs, a call and a value Deep-PK's; a compound a tool gave no answer for is not in that tool's chart, never a zero. Deep-PK is a REST service whose
 * answers cannot be reproduced; the page says so once (`restNote`). With up to four compounds the page draws a radar and bullets; with more, a row for each compound in a table of bars and one of percentiles,
 * because a polygon for each of eleven compounds is a tangle.
 *
 * Pure: no rendering, so `bioactivitiesDashboard.test.mjs` runs it without a browser over the real records of the approved page.
 */
import type { ClusterInput } from './bgcAnnotationDashboard.ts';
import type { CompoundKind } from './compoundMarks.ts';
import { compoundMeasures } from './curatedProfile.ts';
import type { CompoundMeasures } from './curatedProfile.ts';
import { scaffoldName } from './chemicalStructuresDashboard.ts';
import { DEEPPK_CATEGORY_ORDER } from './deeppk.ts';
import { stripScale } from './stripScale.ts';
import type { StripScale } from './stripScale.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');

interface PanelBase {
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
}

/** The compounds of the section, in the order of the clusters: what each is and its name. The marks of every chart are drawn from this order. */
export interface BioCompound {
  key: string;
  name: string;
  kind: CompoundKind;
  clusterId: string;
}

/** More compounds than this and the page draws a row for each compound instead of a radar and bullets. */
export const MANY_COMPOUNDS = 4;

export const RADAR_AXES: readonly { label: string; key: string }[] = [
  { label: 'Mass', key: 'molecular_weight' },
  { label: 'LogP', key: 'logP' },
  { label: 'H donors', key: 'hydrogen_bond_donors' },
  { label: 'H acceptors', key: 'hydrogen_bond_acceptors' },
  { label: 'TPSA', key: 'tpsa' },
  { label: 'QED', key: 'QED' },
  { label: 'Stereo centres', key: 'stereo_centers' },
];

export interface RadarPanel extends PanelBase {
  kind: 'radar';
  axes: readonly { label: string }[];
  /** One polygon for each compound with all seven percentiles: its index in `compounds` and the percentile on each axis. */
  polygons: { index: number; values: number[] }[];
}

interface Rule5Row {
  label: string;
  key: keyof CompoundMeasures['physchem'];
  low: number;
  high: number;
  limit: number | null;
  digits: number;
}

/** The six properties of the bullets, each with the scale of its strip and the limit of the rule of five where it has one; the counts have no decimals. */
export const RULE5: readonly Rule5Row[] = [
  { label: 'Molecular weight, Da', key: 'mw', low: 0, high: 800, limit: 500, digits: 0 },
  { label: 'LogP', key: 'logp', low: -2, high: 9, limit: 5, digits: 1 },
  { label: 'H-bond donors', key: 'hbd', low: 0, high: 10, limit: 5, digits: -1 },
  { label: 'H-bond acceptors', key: 'hba', low: 0, high: 15, limit: 10, digits: -1 },
  { label: 'TPSA, Å²', key: 'tpsa', low: 0, high: 200, limit: null, digits: 0 },
  { label: 'QED', key: 'qed', low: 0, high: 1, limit: null, digits: 2 },
];

const formatted = (value: number, digits: number): string => (digits < 0 ? String(Number(value.toPrecision(12))) : value.toFixed(digits));

export interface BulletsPanel extends PanelBase {
  kind: 'bullets';
  rows: { key: string; label: string; limit: { left: number; text: string } | null; marks: { index: number; left: number; text: string }[]; said: string }[];
  /** The rule-of-five violations of each compound that has a count. */
  violations: { index: number; count: number }[];
}

export interface MatrixPanel extends PanelBase {
  kind: 'matrix';
  columns: { key: string; label: string; limit: string | null }[];
  rows: { index: number; cells: ({ width: number; limit: number | null; over: boolean; text: string } | null)[] }[];
}

export interface ToxPanel extends PanelBase {
  kind: 'tox';
  /** The panel is as wide as the page and lays its bars out in columns (more than four compounds). */
  columns: boolean;
  rows: { index: number; toxic: number; safe: number }[];
}

/** A cell of a table of one row for each compound: its shade (a share of 100) and what it prints. */
export interface FingerprintCell {
  /** `hot` for a percentile above 62: the text takes the light ink. */
  hot: boolean;
  /** 0 to 100, the percentile: the shade. */
  shade: number | null;
  /** A glyph or a number; `''` for a cell of a call that says nothing beyond its colour. */
  text: string;
  /** For a table of calls: `toxic`, `safe`, `positive`, `negative`, `other`. */
  call: string | null;
  title: string;
}

export interface FingerprintPanel extends PanelBase {
  kind: 'fingerprint';
  /** `percentile`: ADMET-AI (the number is the percentile); `drugs`: the seven properties; `calls`: Deep-PK's classification. */
  variant: 'percentile' | 'drugs' | 'calls';
  caption: string;
  groups: { group: string; columns: { key: string; label: string }[] }[];
  rows: { index: number; cells: Record<string, FingerprintCell | null> }[];
  narrow: boolean;
  /** Under a table of Deep-PK's calls: the REST service's one line. */
  restNote: string | null;
}

export interface StripsPanel extends PanelBase {
  kind: 'strips';
  /** The compounds Deep-PK answered for, by index. */
  answered: number[];
  groups: { category: string; rows: { key: string; name: string; scale: StripScale }[] }[];
  pastBreak: boolean;
  logarithmic: boolean;
}

export type BioactivitiesPanel = RadarPanel | BulletsPanel | MatrixPanel | ToxPanel | FingerprintPanel | StripsPanel;

export interface BioactivitiesView {
  figures: { value: string | number | null; label: string }[];
  compounds: BioCompound[];
  panels: BioactivitiesPanel[];
}

/** ADMET-AI's endpoints in the five letters of the acronym; the names are the tool's own keys. */
export const ADMET_GROUPS: readonly (readonly [string, readonly string[]])[] = [
  ['Absorption', ['Caco2_Wang', 'HIA_Hou', 'PAMPA_NCATS', 'Pgp_Broccatelli', 'Bioavailability_Ma', 'Lipophilicity_AstraZeneca', 'Solubility_AqSolDB', 'HydrationFreeEnergy_FreeSolv']],
  ['Distribution', ['BBB_Martins', 'PPBR_AZ', 'VDss_Lombardo']],
  ['Metabolism', ['CYP1A2_Veith', 'CYP2C19_Veith', 'CYP2C9_Veith', 'CYP2D6_Veith', 'CYP3A4_Veith', 'CYP2C9_Substrate_CarbonMangels', 'CYP2D6_Substrate_CarbonMangels', 'CYP3A4_Substrate_CarbonMangels']],
  ['Excretion', ['Half_Life_Obach', 'Clearance_Hepatocyte_AZ', 'Clearance_Microsome_AZ']],
  [
    'Toxicity',
    ['AMES', 'hERG', 'DILI', 'ClinTox', 'Carcinogens_Lagunin', 'LD50_Zhu', 'Skin_Reaction', 'NR-AR', 'NR-AR-LBD', 'NR-AhR', 'NR-Aromatase', 'NR-ER', 'NR-ER-LBD', 'NR-PPAR-gamma', 'SR-ARE', 'SR-ATAD5', 'SR-HSE', 'SR-MMP', 'SR-p53'],
  ],
];

/** The data sets ADMET-AI's endpoint names end with: the author of a data set is no part of what the endpoint measures, so the label drops it (`CYP2C9_Veith` is `CYP2C9`). */
const ADMET_AUTHORS = new Set(['Wang', 'Hou', 'NCATS', 'Broccatelli', 'Ma', 'AstraZeneca', 'AqSolDB', 'FreeSolv', 'Martins', 'AZ', 'Lombardo', 'Veith', 'CarbonMangels', 'Obach', 'Lagunin', 'Zhu']);

export function admetLabel(key: string): string {
  const tokens = key.split('_');
  return (tokens.length > 1 && ADMET_AUTHORS.has(tokens[tokens.length - 1]) ? tokens.slice(0, -1) : tokens).join(' ');
}

/** The percentile above which a cell is dark enough to take the light ink. */
export const HOT_PERCENTILE = 62;

const POSITIVE = new Set(['Inhibitor', 'Substrate', 'Absorbed', 'Bioavailable', 'Penetrable']);

/** What a classification answer of Deep-PK is, for the colour and glyph of its cell. */
export function callKind(label: string): 'toxic' | 'safe' | 'positive' | 'negative' | 'other' {
  if (label === 'Toxic') return 'toxic';
  if (label === 'Safe') return 'safe';
  if (POSITIVE.has(label)) return 'positive';
  return label.startsWith('Non-') ? 'negative' : 'other';
}
const CALL_GLYPHS: Readonly<Record<string, string>> = { safe: '', toxic: '!', positive: '●', negative: '', other: '·' };

function compareCodePoints(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

/** Every Deep-PK endpoint of the compounds by category and name, in code point order (the order the mock-up tool sorts). */
function endpointsOf(compounds: readonly CompoundMeasures[]): { category: string; name: string }[] {
  const seen = new Map<string, { category: string; name: string }>();
  for (const compound of compounds) for (const endpoint of compound.deeppk?.endpoints ?? []) seen.set(`${endpoint.category}\u0000${endpoint.name}`, { category: endpoint.category, name: endpoint.name });
  return [...seen.values()].sort((a, b) => compareCodePoints(a.category, b.category) || compareCodePoints(a.name, b.name));
}

/** The compounds of the clusters with the numbers the tools gave them. */
export function bioCompounds(clusters: readonly ClusterInput[]): (BioCompound & { measures: CompoundMeasures })[] {
  return clusters.flatMap((cluster) =>
    compoundMeasures(cluster.bgc.bioactivity_properties, scaffoldName(cluster.shortId)).map((measures) => ({
      key: `${cluster.bgc.consolidated_id}:${measures.key}`,
      name: measures.name,
      kind: measures.kind,
      clusterId: cluster.bgc.consolidated_id,
      measures,
    })),
  );
}

/** The section of a genome with clusters and no structure to profile: no figure and no panel, so the page says so in one line. */
export const EMPTY_BIOACTIVITIES: BioactivitiesView = { figures: [], compounds: [], panels: [] };

const REST_NOTE = 'REST service, not reproducible.';

/**
 * Section 7 of a dashboard. `null` for an element with no detected cluster or whose clusters have no structure of record to profile. Panels, in the order of the approved page: against the approved
 * drugs, the physicochemical properties, the toxicity calls, ADMET-AI's percentiles, Deep-PK's calls and Deep-PK's measured values.
 */
export function bioactivitiesView(input: { clusters: readonly ClusterInput[] }): BioactivitiesView | null {
  const { clusters } = input;
  if (clusters.length === 0) return null;
  const list = bioCompounds(clusters);
  if (list.length === 0) return null;
  const compounds = list.map((entry) => entry.measures);
  const many = compounds.length > MANY_COMPOUNDS;
  const panels: (BioactivitiesPanel | null)[] = [];

  // against the approved drugs, and the properties against the rule of five
  const withPercentiles = compounds.flatMap((compound, index) => (RADAR_AXES.every((axis) => compound.propertyPercentiles[axis.key] !== undefined) ? [index] : []));
  const drugsUnit = "percentile of each property among DrugBank's approved drugs (ADMET-AI)";
  const drugs: BioactivitiesPanel | null =
    withPercentiles.length === 0
      ? null
      : many
        ? {
            kind: 'fingerprint',
            variant: 'drugs',
            key: 'drugs',
            title: 'Against the approved drugs',
            unit: drugsUnit,
            rule: null,
            span: 4,
            caption: "Percentile of each property among DrugBank's approved drugs",
            groups: [{ group: 'DrugBank percentile', columns: RADAR_AXES.map((axis) => ({ key: axis.key, label: axis.label })) }],
            rows: withPercentiles.map((index) => ({ index, cells: Object.fromEntries(RADAR_AXES.map((axis) => [axis.key, percentileCell(axis.key, compounds[index].propertyPercentiles[axis.key])])) })),
            narrow: false,
            restNote: null,
          }
        : { kind: 'radar', key: 'drugs', title: 'Against the approved drugs', unit: drugsUnit, rule: null, span: 4, axes: RADAR_AXES.map((axis) => ({ label: axis.label })), polygons: withPercentiles.map((index) => ({ index, values: RADAR_AXES.map((axis) => compounds[index].propertyPercentiles[axis.key]) })) };
  const physUnit = many ? 'the line is the limit of the rule of five, where it has one; a bar past it is flagged' : 'the line is the limit of the rule of five, where it has one';
  const withProperties = compounds.flatMap((compound, index) => (Object.values(compound.physchem).some((value) => value !== null) ? [index] : []));
  const phys: BioactivitiesPanel | null =
    withProperties.length === 0 ? null : many ? matrixPanel(compounds, withProperties, physUnit) : bulletsPanel(compounds, withProperties, physUnit);
  // Deep-PK
  const answered = compounds.flatMap((compound, index) => (compound.deeppk !== null && compound.deeppk.endpoints.length > 0 ? [index] : []));
  const endpoints = endpointsOf(compounds);
  const calls = answered.map((index) => new Map((compounds[index].deeppk?.endpoints ?? []).map((endpoint) => [endpoint.name, endpoint] as const)));
  const tox = toxPanel(answered, calls, many ? 12 : 4);
  const profiled = compounds.flatMap((compound, index) => (Object.keys(compound.admet).length > 0 ? [index] : []));
  const admet = admetPanel(compounds, profiled);
  const callsPanel = deepPkCalls(compounds, answered, calls, endpoints);
  const strips = deepPkStrips(compounds, answered, calls, endpoints);
  // with a row for each compound the matrix leads and the toxicity calls, one bar for each compound, take the full width in columns after the two tables of calls; with up to four compounds the page is the one of a Starship
  if (many) panels.push(phys, drugs, admet, callsPanel, tox, strips);
  else panels.push(drugs, phys, tox, admet, callsPanel, strips);

  const qed = compounds.map((compound) => compound.physchem.qed).filter((value): value is number => value !== null);
  const admetCount = ADMET_GROUPS.reduce((sum, [, keys]) => sum + keys.filter((key) => compounds.some((compound) => compound.admet[key] !== undefined)).length, 0);
  return {
    figures: [
      { value: compounds.length, label: 'structures profiled' },
      { value: endpoints.length || null, label: 'Deep-PK endpoints each' },
      { value: admetCount || null, label: 'ADMET-AI endpoints each' },
      { value: qed.length === 0 ? null : `${Math.min(...qed).toFixed(2)} to ${Math.max(...qed).toFixed(2)}`, label: 'QED' },
    ],
    compounds: list.map(({ key, name, kind, clusterId }) => ({ key, name, kind, clusterId })),
    panels: panels.filter((panel): panel is BioactivitiesPanel => panel !== null),
  };
}

const clampPercent = (value: number): number => Math.min(100, Math.max(0, value));

function percentileCell(key: string, percentile: number): FingerprintCell {
  return { hot: percentile > HOT_PERCENTILE, shade: percentile, text: percentile.toFixed(0), call: null, title: `${key}: percentile ${percentile.toFixed(0)} among approved drugs` };
}

function bulletsPanel(compounds: readonly CompoundMeasures[], shown: readonly number[], unit: string): BulletsPanel {
  const rows = RULE5.map((row) => {
    const marks = shown.flatMap((index) => {
      const value = compounds[index].physchem[row.key];
      return value === null ? [] : [{ index, left: clampPercent(((value - row.low) / (row.high - row.low)) * 100), text: formatted(value, row.digits) }];
    });
    const said = marks.map((mark) => `${mark.index} ${mark.text}`).join(', ');
    return {
      key: row.key,
      label: row.label,
      limit: row.limit === null ? null : { left: ((row.limit - row.low) / (row.high - row.low)) * 100, text: String(row.limit) },
      marks,
      said,
    };
  }).filter((row) => row.marks.length > 0);
  return {
    kind: 'bullets',
    key: 'physchem',
    title: 'Physicochemical properties',
    unit,
    rule: null,
    span: 4,
    rows,
    violations: shown.flatMap((index) => (compounds[index].physchem.lipinski === null ? [] : [{ index, count: compounds[index].physchem.lipinski as number }])),
  };
}

/** The matrix for many compounds: a row for each compound and a bar for each property, each strip growing to hold the largest value. */
function matrixPanel(compounds: readonly CompoundMeasures[], shown: readonly number[], unit: string): MatrixPanel {
  const rows: (Rule5Row | { label: string; key: 'lipinski'; low: number; high: number; limit: number | null; digits: number })[] = [
    ...RULE5.map((row) => ({ ...row, label: row.label.startsWith('Molecular') ? 'Mass, Da' : row.label.replace('H-bond', 'H') })),
    { label: 'Violations', key: 'lipinski', low: 0, high: 4, limit: null, digits: -1 },
  ];
  const scale = new Map(
    rows.map((row) => {
      const values = shown.map((index) => compounds[index].physchem[row.key]).filter((value): value is number => value !== null);
      return [row.key, { low: row.low, high: Math.max(row.high, ...values.map((value) => value * 1.04)) }] as const;
    }),
  );
  return {
    kind: 'matrix',
    key: 'physchem',
    title: 'Physicochemical properties',
    unit,
    rule: null,
    span: 8,
    columns: rows.map((row) => ({ key: row.key, label: row.label, limit: row.limit === null ? null : String(row.limit) })),
    rows: shown.map((index) => ({
      index,
      cells: rows.map((row) => {
        const value = compounds[index].physchem[row.key];
        const { low, high } = scale.get(row.key) as { low: number; high: number };
        return value === null ? null : { width: clampPercent(((value - low) / (high - low)) * 100), limit: row.limit === null ? null : ((row.limit - low) / (high - low)) * 100, over: row.limit !== null && value > row.limit, text: formatted(value, row.digits) };
      }),
    })),
  };
}

type Calls = readonly Map<string, { category: string; name: string; task: string; prediction: number | string; probability?: number | null }>[];

function toxPanel(answered: readonly number[], calls: Calls, span: number): ToxPanel | null {
  const rows = answered.flatMap((index, i) => {
    const values = [...calls[i].values()];
    const toxic = values.filter((endpoint) => endpoint.prediction === 'Toxic').length;
    const safe = values.filter((endpoint) => endpoint.prediction === 'Safe').length;
    return toxic + safe > 0 ? [{ index, toxic, safe }] : [];
  });
  if (rows.length === 0) return null;
  const total = Math.max(...rows.map((row) => row.toxic + row.safe));
  return { kind: 'tox', key: 'tox', title: 'Toxicity calls', unit: `of the ${n0(total)} toxicity endpoints with a call (Deep-PK)`, rule: null, span, columns: span === 12, rows };
}

function admetPanel(compounds: readonly CompoundMeasures[], profiled: readonly number[]): FingerprintPanel | null {
  if (profiled.length === 0) return null;
  const groups = ADMET_GROUPS.map(([group, keys]) => ({ group, columns: keys.filter((key) => compounds.some((compound) => compound.admet[key] !== undefined)).map((key) => ({ key, label: admetLabel(key) })) })).filter((group) => group.columns.length > 0);
  return {
    kind: 'fingerprint',
    variant: 'percentile',
    key: 'admet',
    title: 'ADMET-AI: percentile among approved drugs',
    unit: `${n0(groups.reduce((sum, group) => sum + group.columns.length, 0))} endpoints; the number and the shade are the percentile (0 to 100)`,
    rule: null,
    span: 12,
    caption: "ADMET-AI endpoints of each compound as the percentile among DrugBank's approved drugs",
    groups,
    rows: profiled.map((index) => ({
      index,
      cells: Object.fromEntries(
        groups.flatMap((group) =>
          group.columns.map((column) => {
            const value = compounds[index].admet[column.key];
            const percentile = compounds[index].percentiles[column.key];
            return [column.key, percentile === undefined ? null : { ...percentileCell(column.key, percentile), title: `${column.key}: ${value === undefined ? 'no value' : Number(value.toPrecision(3))}, percentile ${percentile.toFixed(0)} among approved drugs` }] as const;
          }),
        ),
      ),
    })),
    narrow: false,
    restNote: null,
  };
}

function deepPkCalls(compounds: readonly CompoundMeasures[], answered: readonly number[], calls: Calls, endpoints: readonly { category: string; name: string }[]): FingerprintPanel | null {
  const groups = DEEPPK_CATEGORY_ORDER.map((category) => ({
    group: category as string,
    columns: endpoints.filter((endpoint) => endpoint.category === category && calls.some((call) => call.get(endpoint.name)?.task === 'classification')).map((endpoint) => ({ key: endpoint.name, label: endpoint.name })),
  })).filter((group) => group.columns.length > 0);
  if (answered.length === 0 || groups.length === 0) return null;
  const method = answered.map((index) => compounds[index].deeppk?.method).find((value) => typeof value === 'string' && value.trim() !== '') ?? null;
  return {
    kind: 'fingerprint',
    variant: 'calls',
    key: 'calls',
    title: 'Deep-PK: the calls',
    unit: 'every classification endpoint, by category',
    rule: null,
    span: 12,
    caption: 'Deep-PK classification endpoints of each compound',
    groups,
    rows: answered.map((index, i) => ({
      index,
      cells: Object.fromEntries(
        groups.flatMap((group) =>
          group.columns.map((column) => {
            const endpoint = calls[i].get(column.key);
            if (endpoint === undefined) return [column.key, null] as const;
            const label = String(endpoint.prediction);
            const call = callKind(label);
            return [column.key, { hot: false, shade: null, text: CALL_GLYPHS[call], call, title: `${column.key}: ${label}${typeof endpoint.probability === 'number' ? ` (probability ${endpoint.probability.toFixed(2)})` : ''}` }] as const;
          }),
        ),
      ),
    })),
    narrow: true,
    restNote: `${REST_NOTE}${method === null ? '' : ` ${method}`}`,
  };
}

function deepPkStrips(compounds: readonly CompoundMeasures[], answered: readonly number[], calls: Calls, endpoints: readonly { category: string; name: string }[]): StripsPanel | null {
  if (answered.length === 0) return null;
  let pastBreak = false;
  let logarithmic = false;
  const groups = DEEPPK_CATEGORY_ORDER.map((category) => ({
    category: category as string,
    rows: endpoints
      .filter((endpoint) => endpoint.category === category && calls.every((call) => call.get(endpoint.name) === undefined || call.get(endpoint.name)?.task === 'regression'))
      .flatMap((endpoint) => {
        const pairs = answered.flatMap((index, i) => {
          const value = calls[i].get(endpoint.name)?.prediction;
          return typeof value === 'number' ? [{ index, value }] : [];
        });
        const scale = stripScale(pairs);
        if (scale === null) return [];
        pastBreak = pastBreak || scale.beyond.length > 0;
        logarithmic = logarithmic || scale.log;
        return [{ key: `${endpoint.category}:${endpoint.name}`, name: endpoint.name, scale }];
      }),
  })).filter((group) => group.rows.length > 0);
  if (groups.length === 0) return null;
  void compounds;
  return {
    kind: 'strips',
    key: 'strips',
    title: 'Deep-PK: the measured values',
    unit:
      'every regression endpoint, as the service answered; one mark for each compound; a strip runs from the lowest to the highest value on its scale' +
      (pastBreak ? '; a mark past the dashed end lies far outside the others (more than ten median absolute deviations from the median): its value is in its title' : '') +
      (logarithmic ? '; a strip marked log is on a logarithmic scale' : ''),
    rule: null,
    span: 12,
    answered: [...answered],
    groups,
    pastBreak,
    logarithmic,
  };
}
