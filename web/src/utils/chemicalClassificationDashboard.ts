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

export type ChemicalClassificationPanel = IciclePanel | ChipsPanel | ParentsPanel | ChamoisPanel | ClassesPanel;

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

/**
 * Section 6 of a dashboard. `null` for an element with no detected cluster. Panels, in the order of the approved page: NP-Classifier, ClassyFire, substituents, alternative parents, the CHAMOIS classes
 * of each cluster and the classes of each cluster.
 */
export function chemicalClassificationView(input: { clusters: readonly ClusterInput[] }): ChemicalClassificationView | null {
  const { clusters } = input;
  if (clusters.length === 0) return null;
  const several = clusters.length > 1;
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
  let chamoisAnswers = 0;
  for (const cluster of clusters) {
    const state = chamoisState(cluster.bgc.chemical_classification);
    if (state !== null && state.kind === 'available') {
      const classes = chamoisProbabilityRows(state.prediction);
      if (classes.length > 0) {
        chamoisAnswers += 1;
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
  const pathways = tally(rows.flatMap((row) => (row.npPathway === null ? [] : row.npPathway.split('; '))));
  const classified = rows.filter((row) => row.npclassifier.length > 0 || row.classyfire.length > 0).length;
  return {
    figures: [
      { value: classified || null, label: 'structures classified' },
      { value: pathways.length === 0 ? null : pathways.length < 3 ? pathways.map(([name]) => name).join(', ') : pathways.length, label: pathways.length < 2 ? 'NP-Classifier pathway' : 'NP-Classifier pathways' },
      { value: chamoisAnswers || null, label: chamoisAnswers === 1 ? 'cluster with a CHAMOIS answer' : 'clusters with a CHAMOIS answer' },
    ],
    panels: panels.filter((panel): panel is ChemicalClassificationPanel => panel !== null),
  };
}
