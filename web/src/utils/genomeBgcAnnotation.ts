/**
 * Section 4 of the GENOME dashboard, BGC Annotation (T804; `docs/redesign/proposal.md` section 6.18, the function `bgc_annotation` (genome branch) of `docs/redesign/tools/build_sections.py`): what the genes of the clusters
 * are, over every cluster at once. A Starship's section reads one cluster against the rest of its element (`utils/bgcAnnotationDashboard.ts`); a genome has no "rest", so each panel counts the clusters or the genes
 * of all of them, and this module adds the panels that need many clusters (the roles of every cluster side by side, the curated label, how close each cluster is to a curated one, the roles by class).
 *
 * Heading figures: the clusters with a curated match (S1, S2), related (S3), weak (S4), the scaffold biosynthesis genes, the tailoring enzymes and the families of regulators and of transporters.
 * Panels, in the user's order: role composition of every cluster; curated label; how close to a curated cluster; protein class (the 12 most frequent); gene roles by class; core enzymes; catalytic checks of
 * the cores; the integrity check, a donut for each kind; precursor and tailoring enzymes (a class with a precursor enzyme is always a row); CAZymes; P450; MEROPS; regulator families; transporter families; the virulence axis; the
 * self-resistance summary (only while the release gate of the track is open: rule RS-6). The domain architecture of the cores is a chart of Chemical Structures (card T805).
 *
 * The web computes no statistic: a panel is a count of records, a gene with no recorded value is in no part of a chart, and a panel the result has no records for is not in the list. Pure: no rendering,
 * so `genomeDashboard.test.mjs` runs it over the real records of the approved page.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { ANNOTATION_ROLES, CLASS_LABELS, CURATED_LABEL_WORDS, bgcAnnotation } from './annotationRecord.ts';
import { cazymePanel, coreCountPanels, integrityPanels, meropsPanel, p450Panel, resistancePanel, virulencePanel } from './bgcAnnotationDashboard.ts';
import type { BgcAnnotationPanel, ClusterInput, FamiliesPanel, FamilyRowView } from './bgcAnnotationDashboard.ts';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from './colorScales.ts';
import { proteinClasses, roleTally, roleWords } from './dashboardGenes.ts';
import type { DashboardGene, ProteinClassRow } from './dashboardGenes.ts';
import { tally, tallyBy } from './dashboardTallies.ts';
import { familyName } from './familyNames.ts';
import { classesInOrder, classTone } from './genomeBgcPrediction.ts';
import type { GenomeCluster } from './genomeBgcPrediction.ts';
import { coreEvidence } from './structureRoute.ts';
import type { CoreView } from './structureRoute.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;
const capitalize = (words: string): string => (words === '' ? words : words[0].toUpperCase() + words.slice(1));

/** The colour of a role's bars and cells: the one the role has everywhere else on the page. */
const roleTone = (role: string): string => (ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK).bg;

/** The roles some gene has, in the order of the vocabulary, a role the vocabulary does not list following in alphabetical order. */
export function rolesInOrder(genes: readonly DashboardGene[]): string[] {
  const present = new Set(genes.flatMap((gene) => (gene.role === null ? [] : [gene.role])));
  return [...ANNOTATION_ROLES.filter((role) => present.has(role)), ...[...present].filter((role) => !(ANNOTATION_ROLES as readonly string[]).includes(role)).sort()];
}

/** The curated labels in the tones of their step (S1 and S2 are the curated matches), and the tone of "no curated label". */
export const LABEL_TONES: Readonly<Record<string, string>> = { S1: '#047857', S2: '#34d399', S3: '#f59e0b', S4: '#94a3b8', none: '#e2e8f0' };

interface Base {
  key: string;
  title: string;
  unit: string;
  /** The rule the panel rests on (`BA-11`), cited by id. */
  rule: string | null;
  span: number;
}

export interface ColumnsPanel extends Base {
  kind: 'columns';
  /** One column for each cluster, in the order of the classes; its parts are its genes by role. */
  items: { key: string; clusterId: string; title: string; parts: Readonly<Record<string, number>>; band: string }[];
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
  /** The classes of the bands, in order. */
  bands: { classWord: string; tone: string }[];
}

export interface LabelsPanel extends Base {
  kind: 'labels';
  rows: { key: string; label: string; words: string; count: number; tone: string; filter: { label: string } | null }[];
}

export interface ClosenessPanel extends Base {
  kind: 'closeness';
  points: { key: string; clusterId: string; x: number; y: number; label: string; tone: string; words: string }[];
  keys: { label: string; words: string; tone: string }[];
}

export interface ClassPanel extends Base {
  kind: 'classes';
  rows: { key: string; label: string; count: number; tone: string | undefined }[];
}

export interface HeatPanel extends Base {
  kind: 'heat';
  /** The rows are the classes of the clusters; the columns the roles some gene has. */
  rows: { key: string; classWord: string; values: number[] }[];
  cols: { key: string; label: string }[];
}

export interface StackedPanel extends Base {
  kind: 'stacked';
  rows: { key: string; label: string; parts: Readonly<Record<string, number>> }[];
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
}

export type GenomeAnnotationPanel = BgcAnnotationPanel | ColumnsPanel | LabelsPanel | ClosenessPanel | ClassPanel | HeatPanel | StackedPanel;

export interface GenomeBgcAnnotationFigures {
  /** The clusters with a curated match, S1 or S2, related (S3) and weak (S4); `null` where no cluster recorded a lookup. */
  curated: number | null;
  related: number | null;
  weak: number | null;
  scaffold: number | null;
  tailoring: number | null;
  regulatorFamilies: number | null;
  transporterFamilies: number | null;
}

export interface GenomeBgcAnnotationView {
  figures: GenomeBgcAnnotationFigures;
  panels: GenomeAnnotationPanel[];
}

// ---------------------------------------------------------------------------------------------------------------------
// The panels
// ---------------------------------------------------------------------------------------------------------------------

const clusterGenes = (genes: readonly DashboardGene[], clusterId: string): DashboardGene[] => genes.filter((gene) => gene.clusterIds.includes(clusterId));

/** Role composition of every cluster: one column for each, grouped by class (the band under a column). */
function columnsPanel(clusters: readonly GenomeCluster[], genes: readonly DashboardGene[]): ColumnsPanel | null {
  const roles = rolesInOrder(genes);
  if (roles.length === 0) return null;
  const order = classesInOrder(clusters);
  return {
    kind: 'columns',
    key: 'role-composition',
    title: 'Role composition of every cluster',
    unit: 'genes; one column for each cluster, grouped by class (the band under a column)',
    rule: 'BA-11',
    span: 12,
    items: order.flatMap(({ classWord, members }) =>
      members.map((cluster) => ({
        key: cluster.id,
        clusterId: cluster.id,
        title: cluster.shortId,
        parts: Object.fromEntries(tallyBy(clusterGenes(genes, cluster.id), (gene) => gene.role)) as Readonly<Record<string, number>>,
        band: classTone(classWord),
      })),
    ),
    tones: Object.fromEntries(roles.map((role) => [role, roleTone(role)])),
    words: Object.fromEntries(roles.map((role) => [role, roleWords(role)])),
    bands: order.map(({ classWord }) => ({ classWord, tone: classTone(classWord) })),
  };
}

/** The clusters by curated label: S1 to S4 and "No curated label" (a cluster whose lookup found no entry); a cluster that was not searched is in no row. */
function labelsPanel(clusters: readonly GenomeCluster[]): LabelsPanel | null {
  const rows: LabelsPanel['rows'] = (['S1', 'S2', 'S3', 'S4'] as const).flatMap((label) => {
    const count = clusters.filter((cluster) => cluster.curatedLabel === label).length;
    return count > 0 ? [{ key: label, label, words: CURATED_LABEL_WORDS[label].word, count, tone: LABEL_TONES[label], filter: { label } }] : [];
  });
  const none = clusters.filter((cluster) => cluster.curatedLookup === 'no_record').length;
  if (none > 0) rows.push({ key: 'none', label: '', words: 'No curated label', count: none, tone: LABEL_TONES.none, filter: null });
  return rows.length === 0 ? null : { kind: 'labels', key: 'curated-label', title: 'Curated label', unit: 'clusters', rule: 'BA-31', span: 3, rows };
}

/** How close each cluster is to a curated one: the share of the reference's genes matched against the mean identity of the matched genes, one point for each cluster with a curated record. */
function closenessPanel(clusters: readonly GenomeCluster[]): ClosenessPanel | null {
  const points: ClosenessPanel['points'] = [];
  for (const cluster of clusters) {
    const match = cluster.curatedMatch;
    if (match === null) continue;
    const source = match.best.sources.find((s) => s.decides && s.identity !== null && s.coverage !== null) ?? match.best.sources.find((s) => s.identity !== null && s.coverage !== null);
    if (source === undefined || source.identity === null || source.coverage === null) continue;
    points.push({
      key: cluster.id,
      clusterId: cluster.id,
      x: source.coverage * 100,
      y: source.identity * 100,
      label: match.label,
      tone: LABEL_TONES[match.label] ?? '#94a3b8',
      words: `${cluster.id}: ${match.label} with ${source.accession}, coverage ${Math.round(source.coverage * 100)}%, mean identity ${Math.round(source.identity * 100)}%`,
    });
  }
  if (points.length === 0) return null;
  const keys = (['S1', 'S2', 'S3', 'S4'] as const).flatMap((label) => (points.some((point) => point.label === label) ? [{ label, words: CURATED_LABEL_WORDS[label].word, tone: LABEL_TONES[label] }] : []));
  return { kind: 'closeness', key: 'curated-closeness', title: 'How close to a curated cluster', unit: 'one point for each cluster with a curated record', rule: null, span: 5, points, keys };
}

/** The 12 most frequent protein classes, each bar in the colour of the role most of its genes carry. */
function classesPanel(genes: readonly DashboardGene[]): ClassPanel | null {
  const classes = proteinClasses(genes);
  if (classes.rows.length === 0) return null;
  return {
    kind: 'classes',
    key: 'protein-class',
    title: 'Protein class',
    unit: `the ${classes.rows.length} most frequent of ${classes.of}; colour is the role`,
    rule: null,
    span: 4,
    rows: classes.rows.map((row: ProteinClassRow) => ({ key: row.classId, label: row.word, count: row.genes, tone: row.role === null ? undefined : roleTone(row.role) })),
  };
}

/** The genes of the clusters by class of cluster and role; a cell is shaded by its share of the row. */
function heatPanel(clusters: readonly GenomeCluster[], genes: readonly DashboardGene[]): HeatPanel | null {
  const roles = rolesInOrder(genes);
  if (roles.length === 0) return null;
  const classOf = new Map(clusters.map((cluster) => [cluster.id, cluster.classWord] as const));
  const rows = classesInOrder(clusters).map(({ classWord }) => ({
    key: classWord,
    classWord,
    values: roles.map((role) => genes.filter((gene) => gene.role === role && gene.clusterIds.some((id) => classOf.get(id) === classWord)).length),
  }));
  return { kind: 'heat', key: 'roles-by-class', title: 'Gene roles by class', unit: 'genes; shading is the share of the row', rule: null, span: 7, rows, cols: roles.map((role) => ({ key: role, label: roleWords(role) })) };
}

/** The cores of every cluster, as the Chemical Structure step recorded them (`null` where no cluster records one). */
function coresOf(clusters: readonly GenomeCluster[]): CoreView[] {
  return clusters.flatMap((cluster) => {
    const evidence = coreEvidence(cluster.bgc.structure_prediction);
    return evidence !== null && evidence.state === 'rows' ? evidence.rows : [];
  });
}

/** How many classes the precursor and tailoring panel lists. */
export const ENZYME_CLASSES_SHOWN = 10;

const classRowWord = (classId: string | null): string => (classId === null ? 'No protein class' : capitalize(CLASS_LABELS[classId] ?? classId.replace(/_/g, ' ')));

/**
 * Precursor and tailoring enzymes by enzyme class, a bar for each class split by the two roles. At most `ENZYME_CLASSES_SHOWN` classes: every class that holds a precursor enzyme is a row, then the
 * most frequent of the others (the unit line says of how many). Rule BA-11.
 */
function enzymesPanel(genes: readonly DashboardGene[]): StackedPanel | null {
  const makers = genes.filter((gene) => gene.role === 'tailoring' || gene.role === 'precursor_biosynthesis');
  if (makers.length === 0) return null;
  const byClass = new Map<string, DashboardGene[]>();
  for (const gene of makers) byClass.set(gene.proteinClass ?? '', [...(byClass.get(gene.proteinClass ?? '') ?? []), gene]);
  const order = [...byClass.entries()].sort((a, b) => (a[0] === '' ? 1 : 0) - (b[0] === '' ? 1 : 0) || b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const first = order.filter(([, members]) => members.some((gene) => gene.role === 'precursor_biosynthesis'));
  const shown = [...first, ...order.filter((entry) => !first.includes(entry)).slice(0, Math.max(0, ENZYME_CLASSES_SHOWN - first.length))];
  return {
    kind: 'stacked',
    key: 'enzymes',
    title: 'Precursor and tailoring enzymes',
    unit: `${plural(makers.length, 'gene', 'genes')} of the two roles, by enzyme class${byClass.size > shown.length ? `; ${shown.length} of ${byClass.size} classes: those with a precursor enzyme, then the most frequent` : ''}`,
    rule: 'BA-11',
    span: 4,
    rows: shown.map(([classId, members]) => ({ key: classId || 'none', label: classRowWord(classId === '' ? null : classId), parts: Object.fromEntries(tallyBy(members, (gene) => gene.role)) as Readonly<Record<string, number>> })),
    tones: { precursor_biosynthesis: roleTone('precursor_biosynthesis'), tailoring: roleTone('tailoring') },
    words: { precursor_biosynthesis: roleWords('precursor_biosynthesis'), tailoring: roleWords('tailoring') },
  };
}

const MOST_FAMILIES = 8;

/** The families a set of clusters hold (the families each cluster's summary lists, once per cluster), the most frequent first. `null` where no cluster's summary records the list. */
function clusterFamilies(clusters: readonly GenomeCluster[], kind: 'tf' | 'tc'): { family: string; clusters: number }[] | null {
  const lists = clusters.flatMap((cluster) => {
    const summary = bgcAnnotation(cluster.bgc);
    if (summary.state !== 'annotated') return [];
    const view = kind === 'tf' ? summary.summary.tfFamilies : summary.summary.tcFamilies;
    return view.state === 'values' ? [view.values] : [];
  });
  if (lists.length === 0) return null;
  return tally(lists.flatMap((values) => [...new Set(values)])).map(([family, n]) => ({ family, clusters: n }));
}

/** Families as rows, each a bar of the clusters that hold it. */
function familiesPanel(
  metadata: unknown,
  held: { family: string; clusters: number }[] | null,
  opts: { kind: 'regulators' | 'transporters'; nameKind: 'tf_family' | 'tc_family'; title: string; unit: string; rule: string; role: string; clusterWord: string },
): FamiliesPanel | null {
  if (held === null || held.length === 0) return null;
  const rows = held.slice(0, MOST_FAMILIES).map((entry): FamilyRowView => {
    const view = familyName(metadata, entry.family, opts.nameKind);
    return { key: entry.family, id: entry.family, name: view.name ?? '', note: view.note, sub: null, parts: { clusters: entry.clusters }, emptyNote: null, tag: null };
  });
  return {
    kind: opts.kind,
    key: opts.kind,
    title: opts.title,
    unit: `${opts.unit}${held.length > MOST_FAMILIES ? `; the ${MOST_FAMILIES} most frequent of ${held.length}` : ''}`,
    rule: opts.rule,
    span: 4,
    rows,
    tones: { clusters: roleTone(opts.role) },
    words: { clusters: 'Clusters' },
    legend: false,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The section
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The BGC Annotation section of a genome: `null` where the result holds no gene summary of any cluster (no annotator ran, or BGC Annotate has not run). The panels are in the order of the approved page;
 * the cluster-specific panels of a Starship (a cluster against its element) do not exist here.
 */
export function genomeBgcAnnotationView(input: { metadata: unknown; clusters: readonly GenomeCluster[]; genes: readonly DashboardGene[] }): GenomeBgcAnnotationView | null {
  const { metadata, clusters, genes } = input;
  if (clusters.length === 0 || !genes.some((gene) => gene.summarised)) return null;
  const inputs: ClusterInput[] = clusters.map((cluster) => ({ bgc: cluster.bgc as ConsolidatedBGC, shortId: cluster.shortId, classWord: cluster.classWord }));
  const cores = coresOf(clusters);
  const counts = cores.length === 0 ? null : coreCountPanels(cores, { key: 'all', title: (title) => title, classesSpan: 5 });
  const regulators = clusterFamilies(clusters, 'tf');
  const transporters = clusterFamilies(clusters, 'tc');
  const roles = new Map(roleTally(genes));
  const labelled = clusters.some((cluster) => cluster.curatedLookup === 'matched' || cluster.curatedLookup === 'no_record');
  const labelCount = (...labels: string[]): number | null => (labelled ? clusters.filter((cluster) => cluster.curatedLabel !== null && labels.includes(cluster.curatedLabel)).length : null);
  const panels: (GenomeAnnotationPanel | null)[] = [
    columnsPanel(clusters, genes),
    labelsPanel(clusters),
    closenessPanel(clusters),
    classesPanel(genes),
    heatPanel(clusters, genes),
    counts?.classes ?? null,
    counts?.checks ?? null,
    ...integrityPanels(genes),
    enzymesPanel(genes),
    cazymePanel(metadata, genes, null),
    p450Panel(metadata, genes, null),
    meropsPanel(metadata, genes, null),
    familiesPanel(metadata, regulators, { kind: 'regulators', nameKind: 'tf_family', title: 'Regulator families', unit: 'clusters holding the family (InterPro, Pfam, CDD)', rule: 'BA-14', role: 'regulation', clusterWord: 'Clusters' }),
    familiesPanel(metadata, transporters, { kind: 'transporters', nameKind: 'tc_family', title: 'Transporter families', unit: 'clusters holding the family (TCDB)', rule: 'BA-19', role: 'transport', clusterWord: 'Clusters' }),
    virulencePanel(metadata, genes),
    resistancePanel(metadata, inputs, genes),
  ];
  return {
    figures: {
      curated: labelCount('S1', 'S2'),
      related: labelCount('S3'),
      weak: labelCount('S4'),
      scaffold: roles.get('scaffold_biosynthesis') ?? null,
      tailoring: roles.get('tailoring') ?? null,
      regulatorFamilies: regulators === null ? null : regulators.length,
      transporterFamilies: transporters === null ? null : transporters.length,
    },
    panels: panels.filter((panel): panel is GenomeAnnotationPanel => panel !== null),
  };
}
