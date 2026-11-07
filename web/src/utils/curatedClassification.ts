/**
 * The classification of the curated compounds of a cluster (T603, board decision 68 D-C1 and D-C5). The ONE reader of `curated_compounds`, `class_set`,
 * `predicted_benchmark`, `kcb_cluster_type` and `metadata.mibig_chemical_class_source` / `_entry`.
 *
 * For a cluster whose structure of record is curated (T602) the Chemical Classification step classifies EACH curated compound (NP-Classifier, ClassyFire, the
 * backbone rule class) beside MIBiG's own classes of it, and the cluster's class is the SET of those (no headline compound). The class of the superseded
 * prediction is in `predicted_benchmark` alone and is never the cluster's class. `mibig_chemical_class` is MIBiG's `class:subclass` of the curated donor
 * (S1/S2) for a joined run; KnownClusterBlast's own `cluster_type` is `kcb_cluster_type`.
 *
 * Nothing is inferred (T125): a record with none of the fields (a report written before T603, a cluster with no curated compound) gives no view and the tab
 * renders exactly as before; every label, class and reason is the producer's string unchanged, and the sentences here only connect them.
 *
 * Pure (types only imported): `curatedClassification.test.mjs` runs it without a browser.
 */
import type { ChemicalClassification, CuratedCompoundClassification } from '../types/bgc';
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
