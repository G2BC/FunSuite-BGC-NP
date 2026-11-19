/**
 * The Chemistry set of the cluster table (T806, `docs/redesign/proposal.md` §6.5): what the Chemical Structure, Chemical Classification and Bioactivity & Properties pages said of each cluster,
 * as the rows of ONE table. It joins the readers those pages used, and reads no record field itself (one reader for each recorded fact): `utils/structureGallery.ts` (which structure the cluster
 * has and why it has none), `utils/curatedChemistry.ts` (the basis of the structure of record), `utils/curatedClassification.ts` (the classes of each compound, and the cluster's own classes),
 * `utils/curatedProfile.ts` (the properties of each compound, as numbers) and `utils/bioactivityScores.ts` (the top predicted bioactivity).
 *
 * THE ROW. A cluster is one group of rows: the cells of the cluster (its route and the basis of its structure of record, its own classes, its top bioactivity) span the group, and each compound of
 * its structure of record is a row of the group (the compounds of a curated match, or the one predicted structure). A cluster with no structure is one row whose structure cell says why, in the
 * producer's words (`NO_STRUCTURE_WHY`, the recorded reason): its compound cells would all say the same, so they are left empty.
 *
 * THE COLUMNS. A column that no cluster has a value for is not drawn (T431): `chemistryColumns` decides it over the rows the table lists, so the head, the cells and the empty row agree. A
 * property is a column only where some compound of some cluster has it; the properties of a compound that has none say so in one cell.
 *
 * Pure: the readers are imported with their `.ts` names; `clusterChemistry.test.mjs` runs it over real records without a browser.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { topBioactivityScore, type BioactivityScore } from './bioactivityScores.ts';
import { BASIS_FACET_WORDS, curatedFacets } from './curatedChemistry.ts';
import { PREDICTED_STRUCTURE_ROW, classificationTableView, clusterClassesView, type ClassRowView, type ClusterClassRow } from './curatedClassification.ts';
import { PREDICTED_PROFILE_ROW, compoundMeasures, curatedPropertyRows, type CompoundMeasures } from './curatedProfile.ts';
import type { StructureScopeView } from './structureCompleteness.ts';
import { galleryEntry } from './structureGallery.ts';
import { routeLabel } from './structureRoute.ts';
import { NO_REASON_RECORDED, bioactivityToolState, stateText } from './toolStates.ts';

/** One compound of a cluster's structure of record, as a row of the table. */
export interface ChemistryCompound {
  key: string;
  /** The compound's name; `Predicted structure` for the cluster's own prediction (it has no name). */
  name: string;
  /** NP-Classifier's pathway / superclass / class and ClassyFire's superclass / class / subclass, each as the tool answered; empty where a tool gave none. */
  npclassifier: string[];
  classyfire: string[];
  /** ClassyFire's class is of the compound without stereochemistry (the service has no entry for this stereoisomer). */
  stereoFree: boolean;
  /** What a predicted structure is OF (the Core scaffold chip); `null` for a curated compound, and for a record that records none. */
  scope: StructureScopeView | null;
  mw: number | null;
  logp: number | null;
  tpsa: number | null;
  qed: number | null;
  lipinski: number | null;
  /** For a compound with none of the five properties: which tool gave none and why, as the record words it (one line); `null` for a compound that has one. */
  missing: string | null;
}

export interface ChemistryRow {
  bgcId: string;
  /** The structure route's word (`Class only`, `Assembled` ...; an older report's old word), or `null` where the record has none: the badge draws it from the record. */
  routeWord: string | null;
  /** The words of the basis of the structure of record (`Curated analogue (S2)`, `Predicted structure`, `No structure`), or `null` where the dataset records none (never inferred). */
  basis: string | null;
  /** The compounds of the structure of record, in the record's order; empty for a cluster with no structure. */
  compounds: ChemistryCompound[];
  /** For a cluster with no structure: the producer's short reason (`NO_STRUCTURE_WHY`, or the deciding reason the record words); `null` for a cluster that has one, and where the producer gave none. */
  why: string | null;
  /** The cluster's own classes (MIBiG's, KnownClusterBlast's as evidence, the rule-based class, the scaffold family): each label with the value as recorded. */
  clusterClasses: ClusterClassRow[];
  topBioactivity: BioactivityScore | null;
}

const PREDICTED_NAME = 'Predicted structure';

/** Why a compound has no property: the tools that gave none, each with the recorded reason. A curated compound is judged by its own record, the predicted structure by the cluster's. */
function missingWords(bgc: ConsolidatedBGC, key: string): string {
  if (key !== PREDICTED_STRUCTURE_ROW) {
    const row = curatedPropertyRows(bgc.bioactivity_properties).find((candidate) => candidate.key === key);
    const reasons = (row?.missing ?? []).filter((m) => m.tool !== 'Deep-PK').map((m) => `${m.tool}: ${m.why ?? NO_REASON_RECORDED}`);
    return reasons.length > 0 ? reasons.join('; ') : NO_REASON_RECORDED;
  }
  return (['pikachu', 'admet_ai'] as const)
    .map((tool) => bioactivityToolState(bgc.bioactivity_properties, tool))
    .filter((state) => state.kind !== 'answered')
    .map((state) => `${state.label}: ${state.word}${stateText(state) ? ` (${stateText(state)})` : ''}`)
    .join('; ');
}

function compoundOf(bgc: ConsolidatedBGC, key: string, name: string, classes: ClassRowView | undefined, measures: CompoundMeasures | undefined, scope: StructureScopeView | null = null): ChemistryCompound {
  const values = [measures?.physchem.mw, measures?.physchem.logp, measures?.physchem.tpsa, measures?.physchem.qed, measures?.physchem.lipinski];
  return {
    key,
    name,
    npclassifier: classes ? [...classes.npclassifier] : [],
    classyfire: classes ? [...classes.classyfire] : [],
    stereoFree: classes?.stereoFree != null,
    scope,
    mw: measures?.physchem.mw ?? null,
    logp: measures?.physchem.logp ?? null,
    tpsa: measures?.physchem.tpsa ?? null,
    qed: measures?.physchem.qed ?? null,
    lipinski: measures?.physchem.lipinski ?? null,
    missing: values.some((value) => value != null) ? null : missingWords(bgc, key),
  };
}

/** The Chemistry row of one cluster. */
export function chemistryRow(bgc: ConsolidatedBGC): ChemistryRow {
  const entry = galleryEntry(bgc);
  const basis = curatedFacets(bgc).basis;
  const head = {
    bgcId: bgc.consolidated_id,
    routeWord: routeLabel(bgc.structure_prediction),
    basis: basis === 'not_recorded' ? null : BASIS_FACET_WORDS[basis],
    clusterClasses: clusterClassesView(bgc.chemical_classification),
    topBioactivity: topBioactivityScore(bgc.bioactivity_properties),
  };
  if (entry.kind === 'none') return { ...head, compounds: [], why: entry.why };
  const classification = classificationTableView(bgc.chemical_classification);
  const classes = new Map((classification?.rows ?? []).map((row) => [row.key, row] as const));
  const measures = new Map(compoundMeasures(bgc.bioactivity_properties, PREDICTED_PROFILE_ROW).map((m) => [m.key, m] as const));
  const compounds =
    entry.kind === 'curated'
      ? entry.record.structures.map((structure) => compoundOf(bgc, structure.key, structure.name, classes.get(structure.key), measures.get(structure.key)))
      : [compoundOf(bgc, PREDICTED_STRUCTURE_ROW, PREDICTED_NAME, classes.get(PREDICTED_STRUCTURE_ROW), measures.get(PREDICTED_PROFILE_ROW), classification?.scope ?? null)];
  return { ...head, compounds, why: null };
}

/** The Chemistry rows of the clusters a table lists, in their order. */
export const chemistryRows = (bgcs: readonly ConsolidatedBGC[]): ChemistryRow[] => bgcs.map(chemistryRow);

/** The properties a compound can have, in the order of the columns. */
export const PROPERTY_IDS = ['mw', 'logp', 'tpsa', 'qed', 'lipinski'] as const;
export type PropertyColumn = (typeof PROPERTY_IDS)[number];

/** The columns of the Chemistry set that are drawn for a list of rows: a column nobody fills is not drawn. */
export interface ChemistryColumns {
  /** The route of the structure and the basis of the structure of record: drawn whenever some cluster has a route or a basis to say. */
  structure: boolean;
  compound: boolean;
  /** Some compound has an NP-Classifier or a ClassyFire label. */
  classes: boolean;
  clusterClasses: boolean;
  properties: PropertyColumn[];
  topBioactivity: boolean;
}

export function chemistryColumns(rows: readonly ChemistryRow[]): ChemistryColumns {
  const compounds = rows.flatMap((row) => row.compounds);
  return {
    structure: rows.some((row) => row.routeWord !== null || row.basis !== null),
    compound: compounds.length > 0,
    classes: compounds.some((compound) => compound.npclassifier.length > 0 || compound.classyfire.length > 0),
    clusterClasses: rows.some((row) => row.clusterClasses.length > 0),
    properties: PROPERTY_IDS.filter((id) => compounds.some((compound) => compound[id] !== null)),
    topBioactivity: rows.some((row) => row.topBioactivity !== null),
  };
}
