/**
 * Section 4 of a dashboard, BGC Annotation (T802; `docs/redesign/proposal.md` section 6.18, the functions `bgc_annotation`, `enzyme_items`, `core_items`, `integrity_item`, `virulence_item` and
 * `resistance_item` of `docs/redesign/tools/build_sections.py`): what the genes of a detected cluster are, against the rest of the element.
 *
 * One view model, `bgcAnnotationView`, for the whole section. It reads each cluster through the readers the app already has (`utils/annotationRecord.ts` `bgcAnnotation` and `curatedMatch`,
 * `utils/structureRoute.ts` `coreEvidence`, `utils/familyNames.ts` for the name of every family id) and the genes through `utils/dashboardGenes.ts`, and it hands the components DATA: an ordered list of
 * panels, each with its rows, its parts and its words. A panel the result has no records for is not in the list (a figure that cannot be drawn is not an empty card): a Starship with no
 * cluster has no section, a result written before the family names draws its families by their id alone, one written before the CAZy families by their gene's `subclass`, and the
 * virulence and resistance panels exist only where the run recorded them.
 *
 * The web computes no statistic. Every number is a count of records (the tallies of `utils/dashboardTallies.ts`); a gene with no recorded value is in no part of a chart; the virulence axis
 * charts the genes the run itself grades `supported` and counts the rest in one line (rule VX-5); the self-resistance summary is drawn only when the release gate of the track is open (rule RS-6,
 * `resistanceGate(metadata).surfaced`). The element-wide panels (the integrity check of each kind, the gene families) count the genes of the whole element and split every bar into the genes of a detected
 * cluster and the rest of the element, so a Starship with two clusters draws them once; `elementPanels` draws the same panels with no split for a Starship with no detected cluster, in Gene
 * Annotation, and for a genome, where every annotated gene is a gene of a cluster.
 *
 * Pure: no rendering, so `bgcAnnotationDashboard.test.mjs` runs it without a browser over the real records of the approved page.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { CLASS_LABELS, HOST_COMPARTMENTS, INTEGRITY_CHECK_TITLE, INTEGRITY_KINDS, INTEGRITY_KIND_LABELS, bgcAnnotation, curatedMatch, hostCompartmentWords, resistanceGate, type CuratedSourceView } from './annotationRecord.ts';
import type { DashboardGene } from './dashboardGenes.ts';
import { roleWords } from './dashboardGenes.ts';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from './colorScales.ts';
import { tally, tallyBy } from './dashboardTallies.ts';
import { familyName } from './familyNames.ts';
import { coreEvidence } from './structureRoute.ts';
import type { CoreView } from './structureRoute.ts';

/** One detected cluster as the section reads it: its record and the names the page prints. */
export interface ClusterInput {
  bgc: ConsolidatedBGC;
  /** `BGC_001`. */
  shortId: string;
  classWord: string;
}

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;
const capitalize = (words: string): string => (words === '' ? words : words[0].toUpperCase() + words.slice(1));

// ---------------------------------------------------------------------------------------------------------------------
// The shapes of the panels
// ---------------------------------------------------------------------------------------------------------------------

/** One row of a family chart: the id (null for a group with none: a class, a type), the name, the line under it and the genes by part. */
export interface FamilyRowView {
  key: string;
  id: string | null;
  name: string;
  /** `deleted from InterPro`, beside the name, where the package's list marks the accession deleted. */
  note: string | null;
  /** The line under the name: the families of a group (`GH5 ×2 · GH55`), its subfamilies. */
  sub: string | null;
  /** The genes by part; the first key of the panel's `tones` is the one the number at the end counts. */
  parts: Readonly<Record<string, number>>;
  /** Stands in place of a bar where no gene is counted. */
  emptyNote: string | null;
  /** A tag after the name: `precursor biosynthesis`. */
  tag: string | null;
}

export interface FamilyChartView {
  rows: FamilyRowView[];
  /** The part keys, the cluster's first, to their colour and their words. */
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
  legend: boolean;
}

interface PanelBase {
  key: string;
  title: string;
  unit: string;
  /** The rule the panel rests on (`BA-11`), cited by id. */
  rule: string | null;
  span: number;
}

export interface RolesPanel extends PanelBase {
  kind: 'roles';
  rows: { key: string; label: string; roles: Readonly<Record<string, number>> }[];
  /** The longest bar's genes: every row of the chart is drawn on this scale. */
  scale: number;
  /** The cluster's genes with no assigned role over its genes (BGC Annotate's `unknown_fraction`), `null` where the summary records none. */
  unknownFraction: number | null;
}

export interface BarsPanel extends PanelBase {
  kind: 'cores' | 'checks' | 'integrity';
  /** A bar chart (`cores`) or the parts of a donut (`checks`, `integrity`). */
  rows: { key: string; label: string; plain: string; count: number; tone: string | null; mono: boolean }[];
  total: number;
  totalLabel: string;
}

export interface DomainsPanel extends PanelBase {
  kind: 'domains';
  rows: { key: string; cluster: string; locusTag: string; canonicalClass: string | null; domains: { key: string; name: string; short: string; title: string }[] }[];
}

export interface FamiliesPanel extends PanelBase, FamilyChartView {
  kind: 'enzymes' | 'cazy' | 'p450' | 'merops' | 'regulators' | 'transporters';
}

export interface Gauge {
  source: string;
  databaseWords: string;
  accession: string;
  /** The matched genes' mean identity, 0 to 1. */
  identity: number;
  identityWords: string;
  lines: string[];
}

export interface CuratedPanel extends PanelBase {
  kind: 'curated';
  cluster: string;
  label: string;
  labelWord: string;
  /** The entry's own name for the compound. */
  entryLabel: string | null;
  gauges: Gauge[];
}

export interface VirulencePanel extends PanelBase {
  kind: 'virulence';
  /** The strength of the evidence, from the genes with a claim to the genes the run grades supported. */
  funnel: { key: string; label: string; count: number; tone: string }[];
  /** The genes the run grades supported, by virulence family, split into the classically secreted and the rest; empty when none is supported. */
  supported: { level: string | null; rows: { key: string; label: string; parts: Readonly<Record<string, number>> }[] } | null;
  /** What is not charted: `12 candidates not charted`, `88 tested, no virulence phenotype`. */
  notCharted: string[];
}

/**
 * Where the secreted proteins of the genes would go once they are inside a PLANT cell (T831, LOCALIZER): the genes called per compartment of the plant cell and the assessed-against-not-assessed
 * split, counts only. **Not the fungal cell's localization** (fungi have no chloroplast), so every label names the compartment as the plant's; it sets no role and no level, and no gene is named.
 */
export interface HostLocalizationPanel extends PanelBase {
  kind: 'hostLocalization';
  /** The genes called per compartment of the plant cell, in the order chloroplast, mitochondrion, nucleus; a gene called for two compartments is counted under each. */
  compartments: { key: string; label: string; count: number; tone: string }[];
  /** The genes LOCALIZER was asked about and the genes it was not, as the parts of one whole; a part of 0 is not drawn. */
  assessed: { key: string; label: string; count: number; tone: string }[];
  /** `17 of 24 secreted proteins asked about were called`: the figures, never a gene. */
  figures: { value: string; label: string }[];
}

export interface ResistancePanel extends PanelBase {
  kind: 'resistance';
  figures: { value: string; label: string }[];
  /** The clusters with a candidate by class, for more than one cluster. */
  byClass: { key: string; label: string; parts: Readonly<Record<string, number>> }[];
  roles: { key: string; label: string; count: number; role: string }[];
  copies: { key: string; label: string; count: number; tone: string }[];
}

export type BgcAnnotationPanel = RolesPanel | BarsPanel | DomainsPanel | FamiliesPanel | CuratedPanel | VirulencePanel | ResistancePanel | HostLocalizationPanel;

export interface BgcAnnotationView {
  /** The clusters with a curated reference of the label S1 or S2, and the label of the first cluster. */
  figures: { curated: number; label: string | null };
  panels: BgcAnnotationPanel[];
}

// ---------------------------------------------------------------------------------------------------------------------
// The element-wide panels: the integrity check and the gene families
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The states of the integrity check, each with its words and its colour; a state this build does not know is printed as recorded. `competent_pirsr` is not a verdict of the record but a slice of
 * the donut (T827, the user's decision of 2026-11-21): a competent verdict whose source is InterProScan's PIRSR rule, which reports a site it finds and never a loss, so it is drawn apart from the
 * competent verdicts of the checks that can also report a loss. Its colour is the token `--dv-pirsr` of the dashboards' set.
 */
export const INTEGRITY_STATES: Readonly<Record<string, { word: string; tone: string }>> = {
  competent: { word: 'Competent', tone: '#047857' },
  competent_pirsr: { word: 'Competent (PIRSR, positive only)', tone: 'var(--dv-pirsr)' },
  truncated_model: { word: 'Truncated model', tone: '#f59e0b' },
  degraded: { word: 'Degraded', tone: '#dc2626' },
  not_applicable: { word: 'Not applicable', tone: 'var(--dv-tone-3)' },
  not_assessed: { word: 'Not assessed', tone: 'var(--dv-tone-4)' },
};

/** The colour of a role's bars: the one the role has everywhere else on the page. */
const roleTone = (role: string): string => (ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK).bg;

/** The tone of each compartment of the HOST PLANT cell (T831), one token per compartment and one value per theme (`--dv-host-*` of `index.css`); a compartment with no token takes the section's bar. */
const HOST_COMPARTMENT_TONES: Readonly<Record<string, string>> = {
  chloroplast: 'var(--dv-host-chloroplast)',
  mitochondrion: 'var(--dv-host-mitochondrion)',
  nucleus: 'var(--dv-host-nucleus)',
};

/** The part of a bar that is not the cluster: the neutral of the page's ramp in the theme in force. */
const REST_TONE = 'var(--dv-tone-3)';

const PARTS_CLUSTER = 'cluster';
const PARTS_REST = 'rest';
const PARTS_ALL = 'genes';

/** The genes of the element by one reading, split into the genes of a detected cluster and the rest; the commonest group first, a group with no value last. Without `inside` there is one part. */
function splitBy<T extends { gene: DashboardGene }, K extends string | null>(items: readonly T[], key: (item: T) => K, inside: ReadonlySet<string> | null): [K, Record<string, number>][] {
  const groups = new Map<K, Record<string, number>>();
  for (const item of items) {
    const group = key(item);
    const parts = groups.get(group) ?? {};
    const part = inside === null ? PARTS_ALL : inside.has(item.gene.locusTag) ? PARTS_CLUSTER : PARTS_REST;
    parts[part] = (parts[part] ?? 0) + 1;
    groups.set(group, parts);
  }
  const total = (parts: Record<string, number>): number => Object.values(parts).reduce((sum, n) => sum + n, 0);
  return [...groups.entries()].sort((a, b) => (a[0] === null ? 1 : 0) - (b[0] === null ? 1 : 0) || total(b[1]) - total(a[1]) || String(a[0]).localeCompare(String(b[0])));
}

const ofGenes = (genes: readonly DashboardGene[]): { gene: DashboardGene }[] => genes.map((gene) => ({ gene }));

function tonesOf(tone: string, inside: ReadonlySet<string> | null): { tones: Record<string, string>; words: Record<string, string> } {
  if (inside === null) return { tones: { [PARTS_ALL]: tone }, words: { [PARTS_ALL]: 'Genes' } };
  return { tones: { [PARTS_CLUSTER]: tone, [PARTS_REST]: REST_TONE }, words: { [PARTS_CLUSTER]: 'In the cluster', [PARTS_REST]: 'Elsewhere on the element' } };
}

/** The gene's class in the words of the class map, the first letter capitalised. */
const classRowWord = (classId: string | null): string => (classId === null ? 'No protein class' : capitalize(CLASS_LABELS[classId] ?? classId.replace(/_/g, ' ')));

/** Names of the members of a group as a line: `GH5 ×2 · GH55 · and 3 more`. */
function membersLine(entries: readonly (readonly [string, number])[], limit = 7): string {
  const shown = entries.slice(0, limit).map(([name, n]) => (n > 1 ? `${name} ×${n}` : name));
  return shown.join(' · ') + (entries.length > limit ? ` · and ${entries.length - limit} more` : '');
}

const INTEGRITY_ASSESSED = new Set(['competent', 'competent_pirsr', 'degraded', 'truncated_model']);

/** The states a donut of one kind draws, in the order of the card's words (T820): `not_applicable` has no kind, so it has no row in either. */
export const INTEGRITY_KIND_ROW_ORDER: readonly string[] = ['competent', 'competent_pirsr', 'degraded', 'truncated_model', 'not_assessed'];

/** One donut of the integrity check over the given genes, `null` unless a check gave some gene a verdict (competent, degraded or truncated model). */
function integrityDonut(genes: readonly DashboardGene[], panel: { key: string; title: string }, order: readonly string[]): BarsPanel | null {
  const read = tallyBy(
    genes.filter((gene) => gene.integrity !== null),
    (gene) => (gene.integrity === 'competent' && gene.integritySource === 'pirsr' ? 'competent_pirsr' : gene.integrity),
  );
  if (read.length === 0 || !read.some(([status]) => INTEGRITY_ASSESSED.has(status))) return null;
  const rank = (status: string): number => (order.indexOf(status) === -1 ? 99 : order.indexOf(status));
  const sorted = [...read].sort((a, b) => rank(a[0]) - rank(b[0]));
  const total = read.reduce((sum, [, n]) => sum + n, 0);
  return {
    kind: 'integrity',
    key: panel.key,
    title: panel.title,
    unit: 'genes',
    rule: 'BA-9',
    span: 4,
    rows: sorted.map(([status, n]) => ({ key: status, label: INTEGRITY_STATES[status]?.word ?? status.replace(/_/g, ' '), plain: INTEGRITY_STATES[status]?.word ?? status.replace(/_/g, ' '), count: n, tone: INTEGRITY_STATES[status]?.tone ?? '#94a3b8', mono: false })),
    total,
    totalLabel: 'genes',
  };
}

/**
 * The integrity check of the genes (rule BA-9), one donut for each kind of check (T820): "Catalytic integrity" over the genes an enzyme's check gave a label, then "Domain integrity" over those of a
 * protein that is no enzyme or a Starship component's domain, each drawn only where some gene of its kind has a verdict. A gene no check applies to (`not_applicable`, no kind) is in neither. A result
 * written before the kinds records none on any gene and gets the one donut it always had, titled "Integrity check": the kind is never inferred.
 */
export function integrityPanels(genes: readonly DashboardGene[]): BarsPanel[] {
  if (!genes.some((gene) => gene.integrityKind !== null)) {
    const all = integrityDonut(genes, { key: 'integrity', title: INTEGRITY_CHECK_TITLE }, Object.keys(INTEGRITY_STATES));
    return all === null ? [] : [all];
  }
  return INTEGRITY_KINDS.flatMap((kind) => {
    const donut = integrityDonut(
      genes.filter((gene) => gene.integrityKind === kind),
      { key: `integrity-${kind}`, title: INTEGRITY_KIND_LABELS[kind] },
      INTEGRITY_KIND_ROW_ORDER,
    );
    return donut === null ? [] : [donut];
  });
}

/** Precursor and tailoring enzymes by enzyme class: every class with a precursor enzyme is a row, and a class with both roles has a row for each. */
function precursorTailoring(genes: readonly DashboardGene[], inside: ReadonlySet<string> | null): FamiliesPanel | null {
  const makers = genes.filter((gene) => gene.role === 'tailoring' || gene.role === 'precursor_biosynthesis');
  if (makers.length === 0) return null;
  const { tones, words } = tonesOf(roleTone('tailoring'), inside);
  const split = splitBy(ofGenes(makers), ({ gene }) => `${gene.proteinClass ?? ''}\u0000${gene.role ?? ''}`, inside);
  const rows = split.map(([group, parts]): FamilyRowView => {
    const [classId, role] = group.split('\u0000');
    return { key: group, id: null, name: classRowWord(classId === '' ? null : classId), note: null, sub: null, parts, emptyNote: null, tag: role === 'precursor_biosynthesis' ? 'precursor biosynthesis' : null };
  });
  return {
    kind: 'enzymes',
    key: 'enzymes',
    title: 'Precursor and tailoring enzymes',
    unit: `${plural(makers.length, 'gene', 'genes')} of the two roles, by enzyme class`,
    rule: 'BA-11',
    span: 4,
    rows,
    tones,
    words,
    legend: inside !== null,
  };
}

const CAZY_PREFIX = /^(GH|GT|PL|CE|AA|CBM)\d/;
const CAZY_CLASS_OF_CLASS = new Set(['carbohydrate_active_enzyme', 'cazy_auxiliary_activity', 'glycosyltransferase']);
const CAZY_DEFAULT_PREFIX: Readonly<Record<string, string>> = { glycosyltransferase: 'GT', cazy_auxiliary_activity: 'AA' };

/**
 * The CAZy families a gene carries, as the summary records them (T810: the catalytic families and then the carbohydrate-binding modules, both shown), else, for a result written before them,
 * the gene's `subclass` where it is a CAZy family, else nothing: the class alone (`GT`, `AA`) is the class of the gene and no family.
 */
function geneCazyFamilies(gene: DashboardGene): string[] {
  if (gene.cazy.state === 'families') return gene.cazy.all;
  return gene.subclass !== null && CAZY_PREFIX.test(gene.subclass) ? [gene.subclass] : [];
}

const cazyPrefix = (family: string): string => /^[A-Z]+/.exec(family)?.[0] ?? family;

/** CAZymes by CAZy class: a gene with a catalytic family and a binding module is counted under both classes it carries. */
export function cazymePanel(metadata: unknown, genes: readonly DashboardGene[], inside: ReadonlySet<string> | null): FamiliesPanel | null {
  const cazymes = genes.filter((gene) => gene.proteinClass !== null && CAZY_CLASS_OF_CLASS.has(gene.proteinClass));
  if (cazymes.length === 0) return null;
  const { tones, words } = tonesOf('#0d9488', inside);
  // each gene under each class it carries; a gene with no recorded family is under the class its protein class stands for
  const classesOf = (gene: DashboardGene): string[] => {
    const families = geneCazyFamilies(gene);
    const prefixes = [...new Set(families.map(cazyPrefix))];
    const fallback = gene.proteinClass === null ? undefined : CAZY_DEFAULT_PREFIX[gene.proteinClass];
    return prefixes.length > 0 ? prefixes : fallback === undefined ? [] : [fallback];
  };
  const counted: { gene: DashboardGene; prefix: string | null }[] = [];
  for (const gene of cazymes) {
    const classes = classesOf(gene);
    if (classes.length === 0) counted.push({ gene, prefix: null });
    for (const prefix of classes) counted.push({ gene, prefix });
  }
  const split = splitBy(counted, (item) => item.prefix, inside);
  const rows = split.map(([prefix, parts]): FamilyRowView => {
    const members = counted.filter((item) => item.prefix === prefix).map((item) => item.gene);
    const named = tally(members.flatMap((gene) => geneCazyFamilies(gene).filter((family) => cazyPrefix(family) === prefix && family !== prefix)));
    const bare = members.filter((gene) => !geneCazyFamilies(gene).some((family) => cazyPrefix(family) === prefix && family !== prefix)).length;
    const view = prefix === null ? null : familyName(metadata, prefix, 'cazy_class');
    const subParts = [named.length > 0 ? membersLine(named) : '', bare > 0 && named.length === 0 ? `${plural(bare, 'gene', 'genes')} with no family in the gene summary` : ''].filter((part) => part !== '');
    return { key: prefix ?? 'none', id: prefix, name: prefix === null ? 'CAZy class not recorded' : (view?.name ?? prefix), note: null, sub: subParts.join('; ') || null, parts, emptyNote: null, tag: null };
  });
  const both = cazymes.filter((gene) => classesOf(gene).length > 1).length;
  return {
    kind: 'cazy',
    key: 'cazy',
    title: 'CAZymes',
    unit: `${plural(cazymes.length, 'gene', 'genes')} of a CAZy class, by class; under each, its families (dbCAN)${both > 0 ? '; a gene with two classes is under both' : ''}`,
    rule: 'BA-22',
    span: 4,
    rows,
    tones,
    words,
    legend: inside !== null,
  };
}

/** P450s by PANTHER family (a grouping, not a CYP name); the eight biggest. */
export function p450Panel(metadata: unknown, genes: readonly DashboardGene[], inside: ReadonlySet<string> | null): FamiliesPanel | null {
  const p450 = genes.filter((gene) => gene.proteinClass === 'cytochrome_p450');
  if (p450.length === 0) return null;
  const { tones, words } = tonesOf(roleTone('tailoring'), inside);
  const familyOf = (gene: DashboardGene): string | null => (gene.subclass ?? '').split(':')[0] || null;
  const rows = splitBy(ofGenes(p450), ({ gene }) => familyOf(gene), inside)
    .slice(0, 8)
    .map(([family, parts]): FamilyRowView => {
      const subfamilies = new Set(p450.filter((gene) => familyOf(gene) === family && (gene.subclass ?? '').includes(':')).map((gene) => gene.subclass)).size;
      const view = family === null ? null : familyName(metadata, family, 'panther_family');
      return { key: family ?? 'none', id: family, name: family === null ? 'No PANTHER family recorded' : (view?.name ?? ''), note: null, sub: subfamilies > 0 ? plural(subfamilies, 'subfamily', 'subfamilies') : null, parts, emptyNote: null, tag: null };
    });
  const release = rows.map((row) => (row.id === null ? null : familyName(metadata, row.id, 'panther_family').release)).find((value) => value !== null && value !== undefined) ?? null;
  return {
    kind: 'p450',
    key: 'p450',
    title: 'P450',
    unit: `${plural(p450.length, 'cytochrome P450', 'cytochromes P450')} by PANTHER family${release === null ? '' : ` (PANTHER ${release})`}: a grouping, not a CYP name`,
    rule: 'BA-27',
    span: 4,
    rows,
    tones,
    words,
    legend: inside !== null,
  };
}

/** Peptidases by MEROPS catalytic type, with the families of each. */
export function meropsPanel(metadata: unknown, genes: readonly DashboardGene[], inside: ReadonlySet<string> | null): FamiliesPanel | null {
  const peptidases = genes.filter((gene) => gene.proteinClass === 'peptidase');
  if (peptidases.length === 0) return null;
  const { tones, words } = tonesOf(roleTone('other_enzymatic'), inside);
  const typeOf = (gene: DashboardGene): string | null => (gene.subclass ?? '').slice(0, 1) || null;
  const rows = splitBy(ofGenes(peptidases), ({ gene }) => typeOf(gene), inside).map(([type, parts]): FamilyRowView => {
    const named = tally(peptidases.filter((gene) => typeOf(gene) === type && gene.subclass !== null).map((gene) => gene.subclass as string));
    const said = named.map(([family]) => familyName(metadata, family, 'merops_family').catalyticType).find((word) => word !== null && word !== undefined) ?? null;
    const name = type === null ? 'No MEROPS family recorded' : said === null ? `Catalytic type ${type}` : `${capitalize(said)} peptidases`;
    return { key: type ?? 'none', id: null, name, note: null, sub: named.length > 0 ? membersLine(named) : null, parts, emptyNote: null, tag: null };
  });
  const release = peptidases.map((gene) => (gene.subclass === null ? null : familyName(metadata, gene.subclass, 'merops_family').release)).find((value) => value !== null && value !== undefined) ?? null;
  return {
    kind: 'merops',
    key: 'merops',
    title: 'MEROPS',
    unit: `${plural(peptidases.length, 'peptidase', 'peptidases')} by catalytic type; under each, its MEROPS families${release === null ? '' : ` (release ${release})`}`,
    rule: 'BA-28',
    span: 4,
    rows,
    tones,
    words,
    legend: inside !== null,
  };
}

/**
 * The element-wide panels of the gene families, in the order of the page: the integrity check (a donut for each kind), precursor and tailoring enzymes, CAZymes, P450, MEROPS and, last, where the
 * genes' secreted proteins would go inside a PLANT cell (T831, drawn only where a gene carries that block). `inside` is the locus tags of the genes of the detected clusters (each bar is then split
 * into the cluster and the rest of the element), or `null` for a Starship with no detected cluster and for a genome (one part).
 */
export function elementPanels(metadata: unknown, genes: readonly DashboardGene[], inside: ReadonlySet<string> | null): BgcAnnotationPanel[] {
  // prettier-ignore
  return [...integrityPanels(genes), precursorTailoring(genes, inside), cazymePanel(metadata, genes, inside), p450Panel(metadata, genes, inside), meropsPanel(metadata, genes, inside)].filter(
    (panel): panel is BarsPanel | FamiliesPanel => panel !== null,
  );
}

// ---------------------------------------------------------------------------------------------------------------------
// The panels of one cluster
// ---------------------------------------------------------------------------------------------------------------------

/** The title of a panel of one cluster: with two clusters or more the cluster's id says which. */
const titled = (title: string, cluster: ClusterInput, several: boolean): string => (several ? `${title}: ${cluster.shortId}` : title);

function rolesPanel(cluster: ClusterInput, genes: readonly DashboardGene[], several: boolean): RolesPanel | null {
  const inside = genes.filter((gene) => gene.clusterIds.includes(cluster.bgc.consolidated_id));
  const outside = genes.filter((gene) => !gene.clusterIds.includes(cluster.bgc.consolidated_id));
  const roles = (set: readonly DashboardGene[]): Record<string, number> => Object.fromEntries(tallyBy(set, (gene) => gene.role));
  if (Object.keys(roles(inside)).length + Object.keys(roles(outside)).length === 0) return null;
  const summary = bgcAnnotation(cluster.bgc);
  return {
    kind: 'roles',
    key: `roles:${cluster.shortId}`,
    title: several ? `Roles: ${cluster.shortId} against the rest of the element` : 'Roles: the cluster against the rest of the element',
    unit: 'genes',
    rule: 'BA-11',
    span: 4,
    rows: [
      { key: 'cluster', label: `Cluster genes (${n0(inside.length)})`, roles: roles(inside) },
      { key: 'rest', label: `Other genes (${n0(outside.length)})`, roles: roles(outside) },
    ],
    scale: Math.max(inside.length, outside.length),
    unknownFraction: summary.state === 'annotated' && summary.summary.unknown !== null ? summary.summary.unknown.fraction : null,
  };
}

/**
 * The two count panels of core enzymes: by the class the routing gives them, and by antiSMASH's active-site check (T802; a genome counts the cores of every cluster at once, T804). `title` words the panel's
 * title and `key` its key; the classes panel is `classesSpan` columns wide.
 */
export function coreCountPanels(cores: readonly CoreView[], opts: { key: string; title: (title: string) => string; classesSpan: number }): { classes: BarsPanel; checks: BarsPanel | null } {
  const classes = tally(cores.map((core) => core.canonicalClass ?? 'not mapped'));
  const out: { classes: BarsPanel; checks: BarsPanel | null } = {
    classes: {
      kind: 'cores',
      key: `cores:${opts.key}`,
      title: opts.title('Core enzymes'),
      unit: 'core enzymes, by the class the routing gives them',
      rule: null,
      span: opts.classesSpan,
      rows: classes.map(([name, n]) => ({ key: name, label: name === 'not mapped' ? 'Not mapped' : name, plain: name === 'not mapped' ? 'Not mapped' : name, count: n, tone: null, mono: name !== 'not mapped' })),
      total: cores.length,
      totalLabel: 'cores',
    },
    checks: null,
  };
  const checks = tally(cores.map((core) => core.integrity.flag));
  if (checks.some(([flag]) => flag !== 'not_assessed')) {
    const tones: Record<string, string> = { passed: '#047857', failed: '#dc2626', not_assessed: 'var(--dv-tone-3)' };
    out.checks = {
      kind: 'checks',
      key: `checks:${opts.key}`,
      title: opts.title('Catalytic checks of the cores'),
      unit: "core enzymes (antiSMASH's active-site finder)",
      rule: null,
      span: 4,
      rows: checks.map(([flag, n]) => ({ key: flag, label: capitalize(flag.replace(/_/g, ' ')), plain: capitalize(flag.replace(/_/g, ' ')), count: n, tone: tones[flag] ?? '#94a3b8', mono: false })),
      total: checks.reduce((sum, [, n]) => sum + n, 0),
      totalLabel: 'cores',
    };
  }
  return out;
}

/**
 * The domain architecture of the core enzymes of one or several clusters (T805: a genome draws it once over every cluster, in section 5): the 12 core enzymes with the most domains, the longest
 * first (a core with one domain has no architecture to show), each with the cluster it lies in; `null` when no core has two domains or more. `where` gives the panel its key, title and width.
 */
export function coreDomainsPanel(clusters: readonly ClusterInput[], where: { key: string; title: string; span: number }): DomainsPanel | null {
  const withDomains = clusters.flatMap((cluster) => {
    const evidence = coreEvidence(cluster.bgc.structure_prediction);
    return evidence === null || evidence.state !== 'rows' ? [] : evidence.rows.filter((core) => core.architecture.length > 1).map((core) => ({ cluster, core }));
  });
  if (withDomains.length === 0) return null;
  const shown = [...withDomains].sort((a, b) => b.core.architecture.length - a.core.architecture.length).slice(0, 12);
  return {
    kind: 'domains',
    key: where.key,
    title: where.title,
    unit:
      (withDomains.length > shown.length ? `the ${shown.length} core enzymes with the most domains, of ${withDomains.length} with two or more` : `the ${plural(shown.length, 'core enzyme', 'core enzymes')} with two or more domains`) +
      ', in order, as the tools recorded them',
    rule: null,
    span: where.span,
    rows: shown.map(({ cluster, core }, i) => ({
      key: `${core.locusTag ?? ''}:${i}`,
      cluster: cluster.shortId,
      locusTag: core.locusTag ?? '',
      canonicalClass: core.canonicalClass,
      domains: core.architecture.map((domain, k) => ({ key: `${domain.name}:${k}`, name: domain.name, short: domainShortName(domain.name), title: `${domain.name}${domain.subtype !== null ? ` (${domain.subtype})` : ''}` })),
    })),
  };
}

/** The core enzymes of the cluster (the Chemical Structure step's evidence): their classes, their active-site checks and the domain architecture of the longest. */
function corePanels(cluster: ClusterInput, several: boolean): { classes: BarsPanel | null; checks: BarsPanel | null; domains: DomainsPanel | null } {
  const evidence = coreEvidence(cluster.bgc.structure_prediction);
  if (evidence === null || evidence.state !== 'rows') return { classes: null, checks: null, domains: null };
  const counts = coreCountPanels(evidence.rows, { key: cluster.shortId, title: (title) => titled(title, cluster, several), classesSpan: 4 });
  return { classes: counts.classes, checks: counts.checks, domains: coreDomainsPanel([cluster], { key: `domains:${cluster.shortId}`, title: titled('Domain architecture of the cores', cluster, several), span: 8 }) };
}

/** The short name a chip prints for a domain (`PKS_KS` is KS, `AMP-binding` is A), at most five characters. */
const DOMAIN_SHORT: readonly (readonly [string, string])[] = [
  ['PKS_', ''],
  ['AMP-binding', 'A'],
  ['Condensation', 'C'],
  ['Thioesterase', 'TE'],
  ['PP-binding', 'PP'],
  ['Epimerization', 'E'],
  ['ACP_PCP', 'ACP'],
];
export function domainShortName(name: string): string {
  let short = name;
  for (const [from, to] of DOMAIN_SHORT) short = short.replace(from, to);
  return short.slice(0, 5);
}

/** The colour of a domain chip, by the first word of its short name; one this build does not know is grey. */
export const DOMAIN_TONES: Readonly<Record<string, string>> = {
  KS: '#4338ca',
  AT: '#0e7490',
  DH: '#b45309',
  ER: '#4d7c0f',
  KR: '#be185d',
  ACP: '#475569',
  PCP: '#475569',
  PP: '#475569',
  cMT: '#6d28d9',
  C: '#b91c1c',
  A: '#047857',
  TE: '#0f172a',
  TD: '#0f172a',
  E: '#7e22ce',
  SAT: '#0f766e',
  PT: '#b45309',
  R: '#0f172a',
};
export const domainTone = (short: string): string => DOMAIN_TONES[short.split('_')[0]] ?? '#64748b';

/** Regulators by InterPro or Pfam family: the families the cluster's summary lists first, then a further family of one of the element's regulators. */
export function regulatorPanel(metadata: unknown, cluster: ClusterInput, genes: readonly DashboardGene[], several: boolean): FamiliesPanel | null {
  const summary = bgcAnnotation(cluster.bgc);
  if (summary.state !== 'annotated' || summary.summary.tfFamilies.state !== 'values') return null;
  const listed = summary.summary.tfFamilies.values;
  const id = cluster.bgc.consolidated_id;
  const regulators = genes.filter((gene) => gene.role === 'regulation' && gene.proteinClass === 'transcription_factor' && gene.subclass !== null);
  const countOf = (family: string, set: (gene: DashboardGene) => boolean): number => regulators.filter((gene) => gene.subclass === family && set(gene)).length;
  const inside = (gene: DashboardGene): boolean => gene.clusterIds.includes(id);
  const outsideFamilies = regulators.filter((gene) => !inside(gene)).map((gene) => gene.subclass as string);
  const families = [...new Set([...listed, ...outsideFamilies])].sort((a, b) => Number(!listed.includes(a)) - Number(!listed.includes(b)) || countOf(b, () => true) - countOf(a, () => true) || a.localeCompare(b));
  if (families.length === 0) return null;
  const rows = families.map((family): FamilyRowView => {
    const view = familyName(metadata, family, 'tf_family');
    return {
      key: family,
      id: family,
      name: view.name ?? '',
      note: view.note,
      sub: null,
      parts: { cluster: countOf(family, inside), rest: countOf(family, (gene) => !inside(gene)) },
      emptyNote: 'a further family of one of the regulators',
      tag: null,
    };
  });
  const inCluster = genes.filter((gene) => inside(gene) && gene.role === 'regulation').length;
  return {
    kind: 'regulators',
    key: `regulators:${cluster.shortId}`,
    title: titled('Regulator families', cluster, several),
    unit: `InterPro and Pfam families of the cluster's ${n0(inCluster)} regulators; the bar counts the regulators that record the family as theirs`,
    rule: 'BA-14',
    span: 4,
    rows,
    tones: { cluster: roleTone('regulation'), rest: REST_TONE },
    words: { cluster: 'In the cluster', rest: 'Elsewhere on the element' },
    legend: true,
  };
}

/** Transporters of the cluster by TCDB family. */
function transporterPanel(metadata: unknown, cluster: ClusterInput, genes: readonly DashboardGene[], several: boolean): FamiliesPanel | null {
  const summary = bgcAnnotation(cluster.bgc);
  if (summary.state !== 'annotated' || summary.summary.tcFamilies.state !== 'values') return null;
  const id = cluster.bgc.consolidated_id;
  const inside = genes.filter((gene) => gene.clusterIds.includes(id) && gene.role === 'transport');
  const rows = summary.summary.tcFamilies.values.map((family): FamilyRowView => {
    const view = familyName(metadata, family, 'tc_family');
    return { key: family, id: family, name: view.name ?? '', note: view.note, sub: null, parts: { cluster: inside.filter((gene) => (gene.subclass ?? '').startsWith(family)).length }, emptyNote: null, tag: null };
  });
  if (rows.length === 0) return null;
  return {
    kind: 'transporters',
    key: `transporters:${cluster.shortId}`,
    title: titled('Transporter families', cluster, several),
    unit: "TCDB families of the cluster's transporters",
    rule: 'BA-19',
    span: 4,
    rows,
    tones: { cluster: roleTone('transport') },
    words: { cluster: 'In the cluster' },
    legend: false,
  };
}

const sourceName = (source: CuratedSourceView): string => (source.source === 'mibig' ? 'MIBiG' : source.source === 'funbgcs' ? 'FunBGCs' : source.source);

/** The gauges of the curated reference: one for each database that gave the label, at most two. */
function curatedPanel(cluster: ClusterInput, several: boolean): CuratedPanel | null {
  const match = curatedMatch(cluster.bgc);
  if (match === null || match.state !== 'matched') return null;
  const deciding = match.best.sources.filter((source) => source.decides && source.identity !== null).slice(0, 2);
  return {
    kind: 'curated',
    key: `curated:${cluster.shortId}`,
    title: `Curated reference match: ${cluster.shortId}`,
    unit: '',
    rule: 'BA-31',
    span: 8,
    cluster: cluster.shortId,
    label: match.label,
    labelWord: match.labelWord,
    entryLabel: match.best.sources[0]?.entryLabel ?? null,
    gauges: deciding.map((source): Gauge => ({
      source: source.source,
      databaseWords: sourceName(source),
      accession: source.accession,
      identity: source.identity as number,
      identityWords: `${((source.identity as number) * 100).toFixed(1)}%`,
      lines: [
        'mean identity of the paired genes',
        ...(source.referenceGenes !== null && source.referenceGenesMatched !== null ? [`${n0(source.referenceGenesMatched)} of ${n0(source.referenceGenes)} reference genes matched`] : []),
        ...(source.orderTau !== null && source.orderPairs !== null ? [`gene order agreement ${source.orderTau.toFixed(2)} over ${n0(source.orderPairs)} pairs`] : []),
        ...(source.relationWords !== null ? [`${source.relationWords}${source.organism !== null ? `: ${source.organism}` : ''}`] : []),
      ],
    })),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The virulence axis and the self-resistance summary (the element's genes)
// ---------------------------------------------------------------------------------------------------------------------

const BACKING_KINDS = ['curated_reference', 'family'];

/** The virulence axis, filtered (rule VX-5): only the genes the run itself grades `supported` are charted by family; the weaker claims are counted in one line. */
export function virulencePanel(metadata: unknown, genes: readonly DashboardGene[]): VirulencePanel | null {
  const read = genes.filter((gene) => gene.virulenceAxis !== null);
  const claimed = read.filter((gene) => gene.virulenceAxis?.association === 'supported' || gene.virulenceAxis?.association === 'candidate');
  if (claimed.length === 0) return null;
  const supported = read.filter((gene) => gene.virulenceAxis?.association === 'supported');
  const backed = claimed.filter((gene) => (gene.virulenceAxis?.kinds ?? []).some((kind) => BACKING_KINDS.includes(kind)));
  const negative = read.filter((gene) => gene.virulenceAxis?.association === 'tested_negative').length;
  const levels = [...new Set(supported.map((gene) => gene.virulenceAxis?.level).filter((level): level is string => level !== null && level !== undefined))].join(', ');
  const byFamily = new Map<string, Record<string, number>>();
  for (const gene of supported) {
    const family = gene.virulenceAxis?.predictedRole ?? 'Family not recorded';
    const parts = byFamily.get(family) ?? {};
    const part = gene.secretionClass === 'classical' ? 'classical' : 'other';
    parts[part] = (parts[part] ?? 0) + 1;
    byFamily.set(family, parts);
  }
  const total = (parts: Record<string, number>): number => Object.values(parts).reduce((sum, n) => sum + n, 0);
  return {
    kind: 'virulence',
    key: 'virulence',
    title: 'Virulence axis',
    unit: 'genes; only the supported genes are charted by family',
    rule: 'VX-5',
    span: 4,
    funnel: [
      { key: 'claim', label: 'With a virulence claim', count: claimed.length, tone: '#fb7185' },
      { key: 'backed', label: 'With a curated reference or a virulence family', count: backed.length, tone: '#e11d48' },
      { key: 'supported', label: 'Supported', count: supported.length, tone: '#9f1239' },
    ],
    supported:
      supported.length === 0
        ? null
        : {
            level: levels === '' ? null : levels,
            rows: [...byFamily.entries()].sort((a, b) => total(b[1]) - total(a[1]) || a[0].localeCompare(b[0])).map(([family, parts]) => ({ key: family, label: family, parts })),
          },
    notCharted: [
      ...(claimed.length - supported.length > 0 ? [`${n0(claimed.length - supported.length)} candidates not charted`] : []),
      ...(negative > 0 ? [`${n0(negative)} tested, no virulence phenotype`] : []),
    ],
  };
}

/**
 * Where the genes' secreted proteins would go inside a PLANT cell (T831, rule BA-54): the genes called per compartment of the plant cell and the genes LOCALIZER was asked about against the genes
 * it was not. `null` where no gene of the set carries the block (a result written before the card, or a run the host gate stopped: LOCALIZER runs only under a declared plant host), so the panel
 * does not exist for a run that never asked; a set whose genes were all asked about and none called keeps the panel, which is a result. Counts only: no gene is named, and nothing here is the
 * fungal cell's localization.
 *
 * It is drawn in the GENE ANNOTATION section of both dashboards (the user's instruction of 2026-11-27), beside the fungal cell's localization panel, not in BGC Annotation: the two Gene
 * Annotation views build it (`starshipDashboard.geneAnnotationView`, `genomeDashboard`) and their sections draw it. It lives here because it reads a `DashboardGene` and shares the panel kinds.
 */
export function hostLocalizationPanel(genes: readonly DashboardGene[]): HostLocalizationPanel | null {
  const read = genes.filter((gene) => gene.hostLocalization !== null);
  if (read.length === 0) return null;
  const assessed = read.filter((gene) => gene.hostLocalization?.status === 'assessed');
  const called = assessed.filter((gene) => (gene.hostLocalization?.compartments ?? []).length > 0);
  const compartments = HOST_COMPARTMENTS.flatMap((compartment) => {
    const count = called.filter((gene) => (gene.hostLocalization?.compartments ?? []).includes(compartment)).length;
    return count === 0 ? [] : [{ key: compartment, label: hostCompartmentWords(compartment), count, tone: HOST_COMPARTMENT_TONES[compartment] ?? 'var(--dv-bar)' }];
  });
  return {
    kind: 'hostLocalization',
    key: 'host-localization',
    title: 'Inside the plant cell',
    unit: 'genes; a gene called for two compartments is counted under each',
    rule: 'BA-54',
    span: 4,
    compartments,
    assessed: [
      { key: 'called', label: 'Called a compartment', count: called.length, tone: 'var(--dv-bar)' },
      { key: 'none', label: 'Asked about, none called', count: assessed.length - called.length, tone: 'var(--dv-tone-3)' },
      { key: 'not_assessed', label: 'Not asked about', count: read.length - assessed.length, tone: 'var(--dv-tone-4)' },
    ].filter((part) => part.count > 0),
    figures: [
      { value: `${n0(called.length)} of ${n0(assessed.length)}`, label: 'secreted proteins asked about were called' },
      ...(read.length - assessed.length > 0 ? [{ value: n0(read.length - assessed.length), label: 'not asked about' }] : []),
    ],
  };
}

/**
 * The self-resistance summary (rule RS-2): how many clusters hold a candidate, by class, and what the candidate genes are. A candidate is a gene of a cluster with a further copy of the same
 * conserved single-copy marker outside every cluster. The genes themselves, with their marker, copies and place, are in the views of each cluster: a dashboard lists none of them.
 * **Drawn only while the release gate of the track is open** (rule RS-6): while it is closed the panel does not exist.
 */
export function resistancePanel(metadata: unknown, clusters: readonly ClusterInput[], genes: readonly DashboardGene[]): ResistancePanel | null {
  if (!resistanceGate(metadata).surfaced) return null;
  const candidates = genes.filter((gene) => gene.selfResistance?.candidate === true);
  if (candidates.length === 0) return null;
  const holders = new Set(candidates.flatMap((gene) => gene.clusterIds));
  const held = clusters.filter((cluster) => holders.has(cluster.bgc.consolidated_id)).length;
  const matched = candidates.filter((gene) => gene.selfResistance?.targetPanelStatus === 'matched').length;
  const insideCore = candidates.filter((gene) => gene.selfResistance?.inCoreExtent === true).length;
  const byClass = clusters.length > 1 ? tally(clusters.map((cluster) => cluster.classWord)).map(([word]) => {
    const members = clusters.filter((cluster) => cluster.classWord === word);
    const withCandidate = members.filter((cluster) => holders.has(cluster.bgc.consolidated_id)).length;
    return { key: word, label: word, parts: { with: withCandidate, without: members.length - withCandidate } as Readonly<Record<string, number>> };
  }) : [];
  const outside = candidates.map((gene) => gene.selfResistance?.copiesOutside).filter((n): n is number => typeof n === 'number');
  return {
    kind: 'resistance',
    key: 'resistance',
    title: 'Self resistance',
    unit: 'clusters and genes; a candidate is a gene of a cluster with a further copy of the same conserved single-copy marker outside every cluster',
    rule: 'RS-2',
    span: 4,
    figures: [
      { value: n0(candidates.length), label: 'candidate genes' },
      { value: `${n0(held)} of ${n0(clusters.length)}`, label: 'clusters' },
      ...(insideCore > 0 ? [{ value: n0(insideCore), label: 'inside a core extent' }] : []),
      ...(matched > 0 ? [{ value: n0(matched), label: 'in a documented target family' }] : []),
    ],
    byClass,
    roles: tallyBy(candidates, (gene) => gene.role).map(([role, n]) => ({ key: role, label: roleWords(role), count: n, role })),
    copies:
      outside.length === 0
        ? []
        : [
            { key: 'one', label: 'One', count: outside.filter((n) => n === 1).length, tone: '#065f46' },
            { key: 'two', label: 'Two', count: outside.filter((n) => n === 2).length, tone: '#10b981' },
            { key: 'three', label: 'Three or more', count: outside.filter((n) => n >= 3).length, tone: '#a7f3d0' },
          ].filter((part) => part.count > 0),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The whole section
// ---------------------------------------------------------------------------------------------------------------------

/**
 * Section 4 of a Starship's dashboard: `null` for an element with no detected cluster (its integrity and gene families are drawn in Gene Annotation, `elementPanels`). The panels are in
 * the order of the approved page; with two clusters or more the cluster-specific panels are drawn for each, the element-wide ones once.
 */
export function bgcAnnotationView(input: { metadata: unknown; clusters: readonly ClusterInput[]; genes: readonly DashboardGene[] }): BgcAnnotationView | null {
  const { metadata, clusters, genes } = input;
  if (clusters.length === 0) return null;
  const several = clusters.length > 1;
  const inside = new Set(genes.filter((gene) => gene.clusterIds.length > 0).map((gene) => gene.locusTag));
  const element = elementPanels(metadata, genes, inside);
  const cores = clusters.map((cluster) => corePanels(cluster, several));
  const integrity = element.filter((panel) => panel.kind === 'integrity');
  const families = element.filter((panel) => panel.kind !== 'integrity');
  const panels = [
    ...clusters.flatMap((cluster, i) => [rolesPanel(cluster, genes, several), cores[i].classes, cores[i].checks]),
    ...integrity,
    ...cores.map((c) => c.domains),
    ...families,
    ...clusters.flatMap((cluster) => [regulatorPanel(metadata, cluster, genes, several), transporterPanel(metadata, cluster, genes, several), curatedPanel(cluster, several)]),
    virulencePanel(metadata, genes),
    resistancePanel(metadata, clusters, genes),
  ].filter((panel): panel is BgcAnnotationPanel => panel !== null && panel !== undefined);
  const matches = clusters.map((cluster) => curatedMatch(cluster.bgc));
  const labels = matches.flatMap((match) => (match !== null && match.state === 'matched' ? [match.label] : []));
  return {
    figures: { curated: labels.filter((label) => label === 'S1' || label === 'S2').length, label: labels[0] ?? null },
    panels,
  };
}
