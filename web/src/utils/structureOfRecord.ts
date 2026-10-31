import type { CuratedArchitecture, CuratedStructure, CuratedSubstrateCall, StructureOfRecordBasis, TierAStructurePrediction } from '../types/bgc';

/**
 * The structure of record of a cluster (T602, board decision 68 D-C1 and D-C2; the user's decision of 2026-10-31, "join after both").
 *
 * The curated match is decided in BGC Annotate and the structure is predicted by Chemical Structure, which run side by side and never read each
 * other; the join of the two (`funsuite curated-join`) says what the structure of a cluster IS: the curated compound set of a same-cluster match (S1),
 * the reference compound of an orthologous-cluster match as an analogue that is not claimed identical (S2), else Chemical Structure's own
 * prediction, else none. When the structure of record is curated the prediction is kept for benchmarking only: it is not the chemistry of the cluster.
 *
 * This file is the ONE reader of `structure_of_record`, `curated_structures`, `superseded_by_curated`, `curated_substrate_calls` and
 * `curated_architecture` (`frontendGuidelines.test.mjs`): no component reads them. Nothing is inferred (T125): a record with no
 * `structure_of_record` (a report as Chemical Structure wrote it, a tree whose steps have not both ended) gives no view and the page renders exactly as
 * before; the reason, the compound names, the origins and the architecture sentence are the join's, unchanged. T606: a curated SMILES is shown as text with its origin and structure source
 * (T618: and drawn by PIKAChU in the join, embedded by the server as `svg_content`, shown as an `<img>` by `CuratedDrawing`; a structure the join could not draw says why).
 *
 * Pure: types only are imported, so `structureOfRecord.test.mjs` runs it without a browser.
 */

/** The words of each basis. Mirrors `STRUCTURE_OF_RECORD_BASES` of `consolidation/models.py` (`dataIngestion.test.mjs` compares the keys). */
export const BASIS_WORDS: Record<StructureOfRecordBasis, string> = {
  curated: 'Curated compound set of the same cluster (S1)',
  curated_analogue: 'Curated analogue from an orthologous cluster (S2): the reference compound, not claimed identical',
  predicted: "Chemical Structure's prediction",
  none: 'No structure',
};

/** What the page says of a prediction the structure of record supersedes. The page's own words: the facts it states are the join's (`superseded_by_curated`). */
export const SUPERSEDED_WORDS =
  'The structure drawn on this page was predicted by the Chemical Structure step. It is kept as a benchmark against the curated compounds: it is not the chemistry of this cluster, and its scaffold is not sent to an external service (ClassyFire, Deep-PK).';

/** One curated compound as the page lists it. */
export interface CuratedStructureView {
  key: string;
  name: string;
  smiles: string;
  formula: string | null;
  origin: string;
  /** Whose structure it is, as recorded (`mibig`, `mibig_retired`, `pubchem_name`; one the page does not know is printed as recorded). */
  structureSource: string;
  conflict: boolean;
  stereoDiscrepancy: boolean;
  /** Every entry that names the compound, as recorded (`mibig:BGC0003307`). */
  sources: string[];
  /** MIBiG's own classes of the compound, as recorded. */
  curatedClasses: string[];
  /** MIBiG's curated bioactivities of the compound the join carries (T604). */
  bioactivities: Array<{ name: string; observed: boolean | null; references: string[] }>;
  /** The methods that establish the structure, as the source words them (T618), in the order recorded; empty = none recorded. */
  evidence: Array<{ method: string | null; details: string | null; references: string[] }>;
  /** PIKAChU's drawing of the structure, or why there is none (T618). */
  drawing: CuratedDrawingView;
}

/** The drawing of a curated structure (T618): `drawn` (the server embedded the file), `not_drawn` (the join says why), `not_embedded` (the join recorded a file the server did not find inside the tree) or `not_recorded` (a join made before T618). */
export type CuratedDrawingView =
  | { state: 'drawn'; markup: string; method: string | null }
  | { state: 'not_drawn'; reason: string }
  | { state: 'not_embedded'; file: string }
  | { state: 'not_recorded' };

/** The words of a drawing that is not there. The first is the join's own reason, so only the other two are the page's. */
export const CURATED_DRAWING_NOT_EMBEDDED = (file: string): string => `The join recorded a drawing (${file}) but the server did not find it inside this results tree; the structure is shown as text.`;
export const CURATED_DRAWING_NOT_RECORDED = 'No drawing is recorded: the join was made before curated structures were drawn (run funsuite curated-join again); the structure is shown as text.';
/** The alt text of a curated drawing: the compound, whose structure it is, and that PIKAChU drew it from the SMILES. */
export const curatedDrawingName = (name: string, smiles: string): string => `Structure of ${name} drawn from its curated SMILES ${smiles}`;
/** The caption of a curated drawing: who drew it. */
export const curatedDrawingCaption = (method: string | null): string => `Drawn by PIKAChU from the curated SMILES${method ? ` (${method})` : ''}; FunSuite draws nothing itself.`;
/** What the card says of a compound whose source records no evidence method. */
export const NO_EVIDENCE_WORDS = 'No evidence method is recorded for this compound.';

/** What each structure source says about the structure (`structure_source` of a curated structure; decision 68 D-C3 and D-C4). A source the page does not know is printed as recorded. */
export const STRUCTURE_SOURCE_WORDS: Readonly<Record<string, string>> = {
  mibig: "the structure of the compound in its active MIBiG entry",
  mibig_retired: 'the structure of a retired MIBiG entry: corroboration only, not a deciding structure',
  pubchem_name: "resolved from the compound's name through PubChem at setup (a compound only FunBGCs names; unique skeletons only): check it against the literature",
};

/** One curated substrate call as the page lists it. */
export interface CuratedSubstrateView {
  domainId: string;
  locusTag: string;
  module: string | null;
  substrate: string;
  alternatives: string[];
  entry: string;
}

/** What the page says of the structure of record of one cluster. */
export interface StructureOfRecordView {
  basis: StructureOfRecordBasis;
  basisWords: string;
  /** The join's reason, unchanged. */
  reason: string;
  superseded: boolean;
  /** The compounds the record names, structured or not. */
  compoundNames: string[];
  structures: CuratedStructureView[];
  substrates: CuratedSubstrateView[];
  /** The architecture check, as the join worded it; null where there was nothing to compare. */
  architecture: { matched: boolean; reason: string } | null;
}

const BASES: readonly StructureOfRecordBasis[] = ['curated', 'curated_analogue', 'predicted', 'none'];

function drawingView(structure: CuratedStructure): CuratedDrawingView {
  if (typeof structure.svg_content === 'string' && structure.svg_content.trim()) return { state: 'drawn', markup: structure.svg_content, method: structure.svg_method ?? null };
  if (structure.svg) return { state: 'not_embedded', file: structure.svg };
  if (structure.svg_error) return { state: 'not_drawn', reason: structure.svg_error };
  return { state: 'not_recorded' };
}

function structureView(structure: CuratedStructure): CuratedStructureView {
  return {
    key: structure.key,
    name: structure.name,
    smiles: structure.smiles,
    formula: structure.formula ?? null,
    origin: structure.structure_origin,
    structureSource: structure.structure_source,
    conflict: structure.structure_conflict === true,
    stereoDiscrepancy: structure.stereo_discrepancy === true,
    sources: [...(structure.sources ?? [])],
    curatedClasses: [...(structure.curated_classes ?? [])],
    bioactivities: (structure.bioactivities ?? []).map((b) => ({ name: b.name, observed: b.observed, references: [...(b.references ?? [])] })),
    evidence: (structure.evidence ?? []).map((e) => ({ method: e.method ?? null, details: e.details ?? null, references: [...(e.references ?? [])] })),
    drawing: drawingView(structure),
  };
}

function substrateView(call: CuratedSubstrateCall): CuratedSubstrateView {
  return {
    domainId: call.domain_id,
    locusTag: call.locus_tag,
    module: call.module ?? null,
    substrate: call.substrate,
    alternatives: (call.substrates ?? []).map((s) => s.name ?? '').filter((name) => name && name !== call.substrate),
    entry: call.entry,
  };
}

function architectureView(architecture: CuratedArchitecture | null | undefined): StructureOfRecordView['architecture'] {
  return architecture ? { matched: architecture.matched, reason: architecture.reason } : null;
}

/**
 * The structure of record of a cluster, or `null` when the record carries none (no join was made: nothing is inferred). A basis the contract does not
 * list is dropped too, so a note the record cannot back is never drawn.
 */
export function structureOfRecordView(prediction: TierAStructurePrediction | null | undefined): StructureOfRecordView | null {
  const record = prediction?.structure_of_record;
  if (!prediction || !record || !BASES.includes(record.basis) || !record.reason) return null;
  const curated = record.basis === 'curated' || record.basis === 'curated_analogue';
  return {
    basis: record.basis,
    basisWords: BASIS_WORDS[record.basis],
    reason: record.reason,
    superseded: curated && prediction.superseded_by_curated === true,
    compoundNames: [...(record.compound_names ?? [])],
    structures: curated ? (prediction.curated_structures ?? []).map(structureView) : [],
    substrates: (prediction.curated_substrate_calls ?? []).map(substrateView),
    architecture: architectureView(prediction.curated_architecture),
  };
}
