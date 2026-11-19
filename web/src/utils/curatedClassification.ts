/**
 * The classification of the curated compounds of a cluster (T603, board decision 68 D-C1 and D-C5). The ONE reader of `curated_compounds`, `class_set`,
 * `predicted_benchmark`, `kcb_cluster_type` and `metadata.mibig_chemical_class_source` / `_entry`.
 *
 * For a cluster whose structure of record is curated (T602) the Chemical Classification step classifies EACH curated compound (NP-Classifier, ClassyFire, the
 * backbone rule class) beside MIBiG's own classes of it, and the cluster's class is the SET of those (no headline compound). The class of the superseded
 * prediction is in `predicted_benchmark` alone and is never the cluster's class. `mibig_chemical_class` is MIBiG's `class:subclass` of the curated donor
 * (S1/S2) for a joined run; KnownClusterBlast's own `cluster_type` is `kcb_cluster_type`.
 *
 * Nothing is inferred (T125): a record with none of the fields (a report written before T603, a cluster with no curated compound) gives no curated view
 * (`curatedClassificationView` is `null`) and the tab draws the cluster's own predicted structure; every label, class and reason is the producer's string unchanged, and the sentences here only connect them.
 *
 * The Chemical Classification tab of a BGC (T770) draws ONE table with a row for each compound of the structure of record: the curated compounds, or, for a cluster whose
 * structure is its prediction, that structure (`classificationTableView`); the cluster's own classes (MIBiG's, the rule-based class, KnownClusterBlast's as evidence) are said once
 * (`clusterClassesView`); the superseded prediction's classes only as a benchmark.
 *
 * Pure (types only imported): `curatedClassification.test.mjs` runs it without a browser.
 */
import type { ChemicalClassification, CuratedCompoundClassification } from '../types/bgc';
import { classyfireFacts, classyfireMatch } from './classyfireMatch.ts';
import { isSkippedReason, serviceReason } from './serviceReasons.ts';
import { structureScope, type StructureScopeView } from './structureCompleteness.ts';

/** What the page says of the superseded prediction's classes (the producer's own sentence is `PREDICTED_BENCHMARK_NOTE`, shown beside them). */
export const BENCHMARK_HEADING = 'Benchmark of the structure engine';

/** The label of the MIBiG class tile, by where the class comes from; a record that says nothing keeps the label it always had. */
export function mibigClassLabel(classification: ChemicalClassification | null | undefined): string {
  const source = classification?.metadata?.mibig_chemical_class_source;
  if (source === 'mibig_biosynthesis_classes') return 'MIBiG Biosynthetic Class (curated donor entry)';
  return 'MIBiG Biosynthetic Class (KnownClusterBlast)';
}

/** The entry the MIBiG class is read from, when the record names one. */
export function mibigClassEntry(classification: ChemicalClassification | null | undefined): string | null {
  const entry = classification?.metadata?.mibig_chemical_class_entry;
  return typeof entry === 'string' && entry ? entry : null;
}

/** One compound as the page lists it. */
export interface CuratedCompoundView {
  key: string;
  name: string;
  origin: string;
  /** MIBiG's own classes of the compound, as recorded. */
  curatedClasses: string[];
  /** Each tool's answer: the label, or the reason it gave none (`null` when the record gives no reason). */
  npclassifier: { label: string | null; why: string | null };
  classyfire: { label: string | null; why: string | null };
}

export interface CuratedClassificationView {
  basis: 'curated' | 'curated_analogue';
  compounds: CuratedCompoundView[];
  /** Per vocabulary, the labels of the set. */
  classSet: Array<{ vocabulary: string; labels: string[] }>;
  disagreement: boolean;
  disagreementIn: string[];
  /** The producer's sentence about the benchmark, its NP-Classifier labels and what the predicted structure is OF (T730: the Core scaffold chip, read by `structureScope` alone); `null` when the prediction is not superseded. */
  benchmark: { note: string; labels: string | null; why: string | null; scope: StructureScopeView | null } | null;
  /** KnownClusterBlast's class of the top hit, kept as evidence. */
  kcbClusterType: string | null;
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null;
}

function reasonOf(compound: CuratedCompoundClassification, tool: 'npclassifier' | 'classyfire'): string | null {
  const meta = compound.metadata ?? {};
  const error = text(meta[`${tool}_error`]);
  if (error) return error;
  const withheld = meta.withheld;
  if (withheld && typeof withheld === 'object') return text((withheld as Record<string, unknown>)[tool]);
  return null;
}

function compoundView(compound: CuratedCompoundClassification): CuratedCompoundView {
  const npLabel = [compound.npclassifier_pathway, compound.npclassifier_class].filter((v): v is string => !!text(v)).join(' / ');
  const cfLabel = [compound.classyfire_superclass, compound.classyfire_class].filter((v): v is string => !!text(v)).join(' / ');
  return {
    key: compound.key,
    name: compound.name,
    origin: compound.structure_origin,
    curatedClasses: [...(compound.curated_classes ?? [])],
    npclassifier: { label: npLabel || null, why: npLabel ? null : reasonOf(compound, 'npclassifier') },
    classyfire: { label: cfLabel || null, why: cfLabel ? null : reasonOf(compound, 'classyfire') },
  };
}

/** The curated classification of a cluster, or `null` when the record carries none. */
export function curatedClassificationView(classification: ChemicalClassification | null | undefined): CuratedClassificationView | null {
  const compounds = classification?.curated_compounds;
  const set = classification?.class_set;
  if (!classification || !compounds || compounds.length === 0 || !set) return null;
  const benchmark = classification.predicted_benchmark;
  const benchmarkLabel = benchmark ? [benchmark.npclassifier_pathway, benchmark.npclassifier_class].filter((v): v is string => !!text(v)).join(' / ') : '';
  return {
    basis: set.basis,
    compounds: compounds.map(compoundView),
    classSet: Object.entries(set.classes ?? {}).map(([vocabulary, labels]) => ({ vocabulary, labels: [...labels] })),
    disagreement: set.class_disagreement === true,
    disagreementIn: [...(set.disagreement_in ?? [])],
    benchmark: benchmark
      ? {
          note: benchmark.note,
          labels: benchmarkLabel || null,
          why: benchmarkLabel ? null : text(benchmark.withheld?.npclassifier) ?? null,
          scope: structureScope(benchmark, 'classes'),
        }
      : null,
    kcbClusterType: text(classification.kcb_cluster_type),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The Chemical Classification tab of a BGC (T770): one table, one row per compound of the structure of record
// ---------------------------------------------------------------------------------------------------------------------

/** NP-Classifier's pathway of each curated compound of a record, by the compound's key (`null` where it gave none): the chemical-space scatter colours a compound's point by it (T772b). */
export function curatedCompoundPathways(classification: ChemicalClassification | null | undefined): Map<string, string | null> {
  return new Map((classification?.curated_compounds ?? []).map((compound) => [compound.key, text(compound.npclassifier_pathway)] as const));
}

/** The name of the one row of a cluster whose structure of record is its prediction. */
export const PREDICTED_STRUCTURE_ROW = 'Predicted structure';

/** The labels of one hierarchy that the record holds, in order (pathway, superclass, class): empty levels are left out, never filled. */
const levels = (...values: unknown[]): string[] => values.map(text).filter((v): v is string => v !== null);

export interface ClassRowView {
  key: string;
  name: string;
  /** Where the structure comes from (`curated:mibig:BGC0002173`); `null` for the predicted structure. */
  origin: string | null;
  /** NP-Classifier: pathway / superclass / class, each as the tool answered it. Empty when it gave no label. */
  npclassifier: string[];
  /** ClassyFire: superclass / class / subclass, each as the service answered it. Empty when it gave no label. */
  classyfire: string[];
  /** NP-Classifier's pathway of the compound (T802: the dashboard names the pathways); `null` where it gave none. A compound that several pathways fit has them joined with `; ` as the tool answered. */
  npPathway: string | null;
  /** ClassyFire's whole hierarchy, the kingdom first (T802: the dashboard's icicle), and the names its answer holds beyond the ranks: the substituents and the alternative parents. */
  classyfireTree: string[];
  substituents: string[];
  alternativeParents: string[];
  /** The class is of the compound without stereochemistry (the service has no entry for this stereoisomer), with the two InChIKeys when the record holds them. */
  stereoFree: { keys: string | null } | null;
  /** MIBiG's own classes of the compound, as recorded. */
  curatedClasses: string[];
  /** A tool that FAILED for this compound (a skipped or withheld answer is no failure and is not said): its name and the recorded reason. */
  failures: Array<{ tool: string; why: string }>;
}

export interface ClassificationTableView {
  /** `predicted` is the cluster's own prediction, `curated` / `curated_analogue` the curated compounds of its structure of record. */
  basis: 'curated' | 'curated_analogue' | 'predicted';
  rows: ClassRowView[];
  /** What the predicted structure is OF (the Core scaffold chip); `null` for curated compounds and a record that records none. */
  scope: StructureScopeView | null;
  /** True when some row has MIBiG classes of its own: the column is drawn only then. */
  hasCuratedClasses: boolean;
  /** True when some row's ClassyFire class is of the compound without stereochemistry: the table says it once. */
  anyStereoFree: boolean;
  /** The superseded prediction's classes, apart; `null` when the prediction is not superseded. */
  benchmark: CuratedClassificationView['benchmark'];
}

function failureOf(record: { metadata?: unknown }, service: 'npclassifier' | 'classyfire', tool: string): { tool: string; why: string } | null {
  const reason = serviceReason(record, service);
  return reason && !isSkippedReason(reason.message) ? { tool, why: reason.message } : null;
}

function stereoFreeOf(record: { metadata?: unknown }): ClassRowView['stereoFree'] {
  const match = classyfireMatch(record as Pick<ChemicalClassification, 'metadata'>);
  return match.state === 'stereo_free' ? { keys: match.keys } : null;
}

function facts(record: { metadata?: unknown }): Pick<ClassRowView, 'substituents' | 'alternativeParents'> {
  const { substituents, alternativeParents } = classyfireFacts(record as Pick<ChemicalClassification, 'metadata'>);
  return { substituents, alternativeParents };
}

function curatedRow(compound: CuratedCompoundClassification): ClassRowView {
  return {
    key: compound.key,
    name: compound.name,
    origin: compound.structure_origin,
    npclassifier: levels(compound.npclassifier_pathway, compound.npclassifier_superclass, compound.npclassifier_class),
    classyfire: levels(compound.classyfire_superclass, compound.classyfire_class, compound.classyfire_subclass),
    npPathway: text(compound.npclassifier_pathway),
    classyfireTree: levels(compound.classyfire_kingdom, compound.classyfire_superclass, compound.classyfire_class, compound.classyfire_subclass),
    ...facts(compound),
    stereoFree: stereoFreeOf(compound),
    curatedClasses: [...(compound.curated_classes ?? [])],
    failures: [failureOf(compound, 'npclassifier', 'NP-Classifier'), failureOf(compound, 'classyfire', 'ClassyFire')].filter((f): f is { tool: string; why: string } => f !== null),
  };
}

/**
 * The table of the compounds the cluster's classes are of, or `null` when the record holds no label to put in one. A cluster whose structure of record is curated has a row
 * for each curated compound; any other has one row, its predicted structure, from the record's own `npclassifier_*` and `classyfire_*` fields (a tool that gave this record no
 * answer is the tab's `ToolStatesList` failure line, not a row of dashes).
 */
export function classificationTableView(classification: ChemicalClassification | null | undefined): ClassificationTableView | null {
  if (!classification) return null;
  const curated = curatedClassificationView(classification);
  const benchmark = curated?.benchmark ?? null;
  if (curated) {
    const rows = (classification.curated_compounds ?? []).map(curatedRow);
    return {
      basis: curated.basis,
      rows,
      scope: null,
      hasCuratedClasses: rows.some((r) => r.curatedClasses.length > 0),
      anyStereoFree: rows.some((r) => r.stereoFree !== null),
      benchmark,
    };
  }
  const np = levels(classification.npclassifier_pathway, classification.npclassifier_superclass, classification.npclassifier_class);
  const cf = levels(classification.classyfire_superclass, classification.classyfire_class, classification.classyfire_subclass);
  if (np.length === 0 && cf.length === 0) return null;
  const stereoFree = cf.length > 0 ? stereoFreeOf(classification) : null;
  return {
    basis: 'predicted',
    rows: [{ key: PREDICTED_STRUCTURE_ROW, name: PREDICTED_STRUCTURE_ROW, origin: null, npclassifier: np, classyfire: cf, npPathway: text(classification.npclassifier_pathway), classyfireTree: levels(classification.classyfire_kingdom, ...cf), ...facts(classification), stereoFree, curatedClasses: [], failures: [] }],
    scope: structureScope(classification, 'classes'),
    hasCuratedClasses: false,
    anyStereoFree: stereoFree !== null,
    benchmark: null,
  };
}

export interface ClusterClassRow {
  id: 'mibig' | 'kcb' | 'rule' | 'scaffold';
  label: string;
  value: string;
}

/** The kinds of class a cluster has apart from its compounds', each once: MIBiG's, KnownClusterBlast's as evidence (only where it is not already MIBiG's), the rule-based class, the scaffold family. */
export function clusterClassesView(classification: ChemicalClassification | null | undefined): ClusterClassRow[] {
  if (!classification) return [];
  const rows: ClusterClassRow[] = [];
  const mibig = text(classification.mibig_chemical_class);
  if (mibig) {
    const entry = mibigClassEntry(classification);
    rows.push({ id: 'mibig', label: mibigClassLabel(classification), value: entry ? `${mibig} (${entry})` : mibig });
  }
  const kcb = text(classification.kcb_cluster_type);
  if (kcb && kcb !== mibig) rows.push({ id: 'kcb', label: 'KnownClusterBlast class of the top hit (evidence)', value: kcb });
  const rule = text(classification.funsuite_rule_based_class);
  if (rule) rows.push({ id: 'rule', label: 'Rule-based class', value: rule });
  const scaffold = text(classification.scaffold_family);
  if (scaffold) rows.push({ id: 'scaffold', label: 'Structural Scaffold Topology', value: scaffold });
  return rows;
}

/** What a cluster is called where the pipeline's rules gave it no class: the producer's value is `null`, and a dashboard counts those clusters under this word, apart from the clusters with no Chemical Classification record. */
export const RULE_NOT_ASSIGNED = 'not assigned';

/**
 * The rule-based class of a cluster (`funsuite_rule_based_class`, the class the backbone rule gives it; T805): the producer's word, `RULE_NOT_ASSIGNED` for a cluster the step recorded and the rules
 * gave no class, and `null` for a cluster the step has no record for (a report written before it, a sample that was not classified): nothing is said of a cluster that was not asked.
 */
export function ruleBasedClass(classification: ChemicalClassification | null | undefined): string | null {
  if (!classification) return null;
  return text(classification.funsuite_rule_based_class) ?? RULE_NOT_ASSIGNED;
}
