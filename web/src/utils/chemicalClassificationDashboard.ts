/**
 * Section 6 of a dashboard, Chemical Classification (T802; `docs/redesign/proposal.md` section 6.18, the function `chemical_classification` of `docs/redesign/tools/build_sections.py`): the classes of
 * the structures of record by NP-Classifier and by ClassyFire, ClassyFire's substituents and alternative parents, the classes CHAMOIS predicts for the cluster and the classes of the cluster itself.
 *
 * One view model, `chemicalClassificationView`, over the readers the app already has (`curatedClassification.ts` `classificationTableView` and `clusterClassesView`, `chamois.ts`). A class is the
 * tool's own word, passed on unchanged; a structure a tool gave no class is in none of its blocks; a panel with no records is not in the list. A class of a compound is of the compound
 * without stereochemistry where ClassyFire had no entry for the stereoisomer (the table of the Chemical Classification view carries the dagger): a dashboard counts classes and says so in
 * the unit of the panel only where it applies.
 *
 * Pure: no rendering, so `chemicalClassificationDashboard.test.mjs` runs it without a browser.
 */
import type { ClusterInput } from './bgcAnnotationDashboard.ts';
import { chamoisProbabilityRows, chamoisState, CHAMOIS_MIN_PROBABILITY } from './chamois.ts';
import type { ChamoisProbabilityRow } from './chamois.ts';
import { classificationTableView, clusterClassesView } from './curatedClassification.ts';
import type { ClassRowView, ClusterClassRow } from './curatedClassification.ts';
import { tally } from './dashboardTallies.ts';

const n0 = (n: number): string => n.toLocaleString('en-US');

interface PanelBase {
  key: string;
  title: string;
  unit: string;
  rule: string | null;
  span: number;
}

export interface IciclePanel extends PanelBase {
  kind: 'icicle';
  /** The classes of each structure, from the top down, in the tool's words. */
  paths: string[][];
  tone: string;
  name: string;
}

export interface ChipsPanel extends PanelBase {
  kind: 'chips';
  chips: { name: string; count: number }[];
}

export interface ParentsPanel extends PanelBase {
  kind: 'parents';
  rows: { key: string; name: string; count: number }[];
}

export interface ChamoisPanel extends PanelBase {
  kind: 'chamois';
  rows: ChamoisProbabilityRow[];
  /** The floor a class counts from, drawn as a line. */
  floor: number;
}

export interface ClassesPanel extends PanelBase {
  kind: 'classes';
  rows: ClusterClassRow[];
}

/** The clusters of a genome by the class the backbone rule gave them (T805, `utils/genomeChemicalClassification.ts`). */
export interface RuleClassPanel extends PanelBase {
  kind: 'ruleclass';
  rows: { key: string; label: string; count: number; tone: string }[];
  total: number;
}

/** The clusters by their consensus class (BGC Mining's) against the rule-based class, a count in each cell. */
export interface ClassAgreementPanel extends PanelBase {
  kind: 'agreement';
  rows: { key: string; classWord: string; values: number[] }[];
  cols: { key: string; label: string }[];
}

/** The CHAMOIS classes of every cluster of a genome as one table: a column for each cluster with an answer, a row for each of the commonest classes, a filled cell for a class at the floor. */
export interface ChamoisTablePanel extends PanelBase {
  kind: 'chamoistable';
  columns: { key: string; clusterId: string; shortId: string; classWord: string; tone: string }[];
  /** One row for each of the commonest classes; `cells` is the probability of the class in each column, `null` where it does not count. */
  rows: { key: string; name: string; clusters: number; cells: (number | null)[] }[];
  /** The columns are too many for an id on each: a band names the class of the cluster and the id is in the title. */
  banded: boolean;
  bands: { classWord: string; tone: string }[];
  /** The floor a class counts from. */
  floor: number;
}

export type ChemicalClassificationPanel = IciclePanel | ChipsPanel | ParentsPanel | ChamoisPanel | ClassesPanel | RuleClassPanel | ClassAgreementPanel | ChamoisTablePanel;

export interface ChemicalClassificationView {
  figures: { value: string | number | null; label: string }[];
  panels: ChemicalClassificationPanel[];
}

/** How many substituents the cloud lists, and how many alternative parents the chart. */
export const SUBSTITUENTS_SHOWN = 24;
export const PARENTS_SHOWN = 8;

/** The tone of both hierarchies: the section's own bar tone, the one whose paper text the icicle's first level holds at 4.5:1 in both themes (the two are told apart by their titles). */
const NP_TONE = 'var(--dv-bar)';
const CLASSYFIRE_TONE = 'var(--dv-bar)';

/** The rows of the structures of record of every cluster, in the order of the clusters. */
function classRows(clusters: readonly ClusterInput[]): ClassRowView[] {
  return clusters.flatMap((cluster) => classificationTableView(cluster.bgc.chemical_classification)?.rows ?? []);
}

/** What the structures of record of the clusters are classified as: the four panels about the compounds, and the numbers the heading line counts. */
export interface CompoundClasses {
  panels: ChemicalClassificationPanel[];
  /** The structures that at least one of the two tools classified. */
  classified: number;
  /** The NP-Classifier pathways the structures have, the commonest first. */
  pathways: [string, number][];
}

/**
 * NP-Classifier, ClassyFire, the substituents and the alternative parents of the structures of record of `clusters` (a genome draws these over every cluster, a Starship over its one): each hierarchy is
 * the classes the tool answered for each structure, from the top down; a structure a tool gave no class is in none of its blocks.
 */
export function compoundClassPanels(clusters: readonly ClusterInput[]): CompoundClasses {
  const rows = classRows(clusters);
  const npPaths = rows.filter((row) => row.npclassifier.length > 0).map((row) => row.npclassifier);
  const cfPaths = rows.filter((row) => row.classyfireTree.length > 0).map((row) => row.classyfireTree);
  const substituents = tally(rows.flatMap((row) => row.substituents));
  const parents = tally(rows.flatMap((row) => row.alternativeParents));
  const panels: (ChemicalClassificationPanel | null)[] = [
    npPaths.length === 0
      ? null
      : { kind: 'icicle', key: 'np', title: 'NP-Classifier', name: 'NP-Classifier classes of the compounds', tone: NP_TONE, paths: npPaths, unit: `${n0(npPaths.length)} structures; pathway, superclass, class; a block is as tall as its number of structures`, rule: null, span: 6 },
    cfPaths.length === 0
      ? null
      : { kind: 'icicle', key: 'classyfire', title: 'ClassyFire', name: 'ClassyFire classes of the compounds', tone: CLASSYFIRE_TONE, paths: cfPaths, unit: `${n0(cfPaths.length)} structures; kingdom, superclass, class, subclass`, rule: null, span: 6 },
    substituents.length === 0
      ? null
      : { kind: 'chips', key: 'substituents', title: 'Substituents', unit: `ClassyFire's substituents, with the number of the ${n0(cfPaths.length)} structures that carry each`, rule: null, span: 6, chips: substituents.slice(0, SUBSTITUENTS_SHOWN).map(([name, count]) => ({ name, count })) },
    parents.length === 0
      ? null
      : { kind: 'parents', key: 'parents', title: 'Alternative parents', unit: 'compounds', rule: null, span: 6, rows: parents.slice(0, PARENTS_SHOWN).map(([name, count]) => ({ key: name, name, count })) },
  ];
  return {
    panels: panels.filter((panel): panel is ChemicalClassificationPanel => panel !== null),
    classified: rows.filter((row) => row.npclassifier.length > 0 || row.classyfire.length > 0).length,
    pathways: tally(rows.flatMap((row) => (row.npPathway === null ? [] : row.npPathway.split('; ')))),
  };
}

/** The heading figure that names the pathways: their names for one or two, their number for more. */
export function pathwaysFigure(pathways: readonly [string, number][]): { value: string | number | null; label: string } {
  return { value: pathways.length === 0 ? null : pathways.length < 3 ? pathways.map(([name]) => name).join(', ') : pathways.length, label: pathways.length < 2 ? 'NP-Classifier pathway' : 'NP-Classifier pathways' };
}

/** The clusters CHAMOIS answered for (`available`: it ran and predicted the region, possibly with no class at the floor), the figure `clusters with a CHAMOIS answer` counts. */
export function chamoisAnswered(clusters: readonly ClusterInput[]): number {
  return clusters.filter((cluster) => chamoisState(cluster.bgc.chemical_classification)?.kind === 'available').length;
}

/**
 * Section 6 of a dashboard. `null` for an element with no detected cluster. Panels, in the order of the approved page: NP-Classifier, ClassyFire, substituents, alternative parents, the CHAMOIS classes
 * of each cluster and the classes of each cluster. A genome's section 6 is `utils/genomeChemicalClassification.ts`.
 */
export function chemicalClassificationView(input: { clusters: readonly ClusterInput[] }): ChemicalClassificationView | null {
  const { clusters } = input;
  if (clusters.length === 0) return null;
  const several = clusters.length > 1;
  const compounds = compoundClassPanels(clusters);
  const panels: ChemicalClassificationPanel[] = [...compounds.panels];
  for (const cluster of clusters) {
    const state = chamoisState(cluster.bgc.chemical_classification);
    if (state !== null && state.kind === 'available') {
      const classes = chamoisProbabilityRows(state.prediction);
      if (classes.length > 0) {
        panels.push({
          kind: 'chamois',
          key: `chamois:${cluster.shortId}`,
          title: `CHAMOIS classes: ${cluster.shortId}`,
          unit: `probability of each ChemOnt class; a class counts from ${CHAMOIS_MIN_PROBABILITY} (the line)`,
          rule: 'CC-10',
          span: 6,
          rows: classes,
          floor: CHAMOIS_MIN_PROBABILITY,
        });
      }
    }
    const facts = clusterClassesView(cluster.bgc.chemical_classification);
    if (facts.length > 0) panels.push({ kind: 'classes', key: `classes:${cluster.shortId}`, title: several ? `Classes of the cluster: ${cluster.shortId}` : 'Classes of the cluster', unit: '', rule: null, span: 6, rows: facts });
  }
  const answered = chamoisAnswered(clusters);
  return {
    figures: [
      { value: compounds.classified || null, label: 'structures classified' },
      pathwaysFigure(compounds.pathways),
      { value: answered || null, label: answered === 1 ? 'cluster with a CHAMOIS answer' : 'clusters with a CHAMOIS answer' },
    ],
    panels,
  };
}
