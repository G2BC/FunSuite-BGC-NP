import type {
  AnnotationEvidence,
  AnnotationFlagName,
  AnnotationRole,
  ConsolidatedBGC,
  EvidenceClass,
  EvidenceLevel,
  GeneFeature,
  IntegrityStatus,
} from '../types/bgc';
import { BGC_ANNOTATE, CHEMICAL_STRUCTURE, stepTitle } from './steps.ts';

/**
 * BGC Annotate's summaries in the words the page uses (T281; `docs/bgc_annotate.md` §2.2, §4, §5, §6; data dictionary §8).
 *
 * The server's merge puts BGC Annotate's summary of a gene on `GeneFeature.annotation` and its summary of a BGC on
 * `ConsolidatedBGC.annotation` (T263). This file is the ONE reader of both and of their fields (`frontendGuidelines.test.mjs`
 * fails a read of `.annotation`, `.context_rows`, `.role_counts`, `.evidence_ids`, `.tools_run` ... anywhere else, the scan
 * `structureRoute.ts` set up for the structure route, T231): a component gets a view, never the record.
 *
 * - THE WORDS are the producer's. A role is said as reconciliation says it in its template summaries (`ROLE_WORDS` of
 *   `bgc_annotate/reconcile.py`), a level by its name in the vocabulary (`annotation_vocab.yaml`), a role's meaning and MIBiG
 *   categories, an integrity value's assessment, a flag's policy and an evidence class's ECO term likewise; a protein class by
 *   its label in `resources/annotation_class_map.yaml`; a policy by its title in spec §6.2 and an integrity value by its
 *   meaning in spec §4.4. `annotationRecord.test.mjs` reads each of those files and compares, so none can drift unseen. A
 *   value the mirrors do not know (a newer vocabulary) is shown as recorded, never mapped to another.
 * - THE RECORD'S STRINGS (the template `summary`, a flag's `reason`, a conflict's `note`, `localization`, the families, the
 *   evidence ids, a row's label, tool, version and method) are passed on unchanged.
 * - WHAT IS NOT THERE says why, and an absent field is never worded like an empty one: no summary for a BGC
 *   (`not_in_dataset`), a summary of a run that ran no annotator (`no_annotator`: every gene E5 / unknown, the absence of an
 *   annotation and not a finding), an annotator that did not search a gene (`tools_run`: "not run", never "none found"), a
 *   value only one annotator sets that it did not set (integrity, localization, TM count, the TF and TC families), and the
 *   BGC-level rows: absent from the dataset (`context_rows` missing: card T350 may serve them per BGC) or recorded as none.
 * - THE EVIDENCE ROWS of a gene are not in the dataset (the server sends the summaries; the rows are
 *   `bgc_annotate/evidence/<annotator>.tsv`): a gene's evidence ids are listed with where their rows are, and only the rows the
 *   dataset holds (a BGC's own `context_rows`) are shown in full, with tool, version, method and level hint.
 *
 * Pure: types and the step catalogue only are imported, so `annotationRecord.test.mjs` runs it without a browser.
 */

// ---------------------------------------------------------------------------------------------------------------------
// Mirrors of the producer's files (each checked against its file by annotationRecord.test.mjs)
// ---------------------------------------------------------------------------------------------------------------------

/** The 13 roles of `annotation_vocab.yaml`, in its order (decision 38). */
export const ANNOTATION_ROLES: readonly AnnotationRole[] = [
  'scaffold_biosynthesis',
  'tailoring',
  'precursor_biosynthesis',
  'activation_processing',
  'transport',
  'regulation',
  'resistance_immunity',
  'other_enzymatic',
  'starship_machinery',
  'te_derived',
  'housekeeping_likely',
  'unknown_conserved',
  'unknown',
];

/** How a role is said: `ROLE_WORDS` of `src/funsuite_bgc_np/bgc_annotate/reconcile.py`, the words of every gene summary. */
export const ROLE_WORDS: Readonly<Record<AnnotationRole, string>> = {
  scaffold_biosynthesis: 'Scaffold biosynthesis',
  tailoring: 'Tailoring',
  precursor_biosynthesis: 'Precursor biosynthesis',
  activation_processing: 'Activation / processing',
  transport: 'Transport',
  regulation: 'Regulation',
  resistance_immunity: 'Resistance / immunity',
  other_enzymatic: 'Other enzymatic',
  starship_machinery: 'Starship machinery (candidate captain)',
  te_derived: 'Transposable-element-derived',
  housekeeping_likely: 'Housekeeping (likely)',
  unknown_conserved: 'Unknown, conserved',
  unknown: 'Unknown',
};

/** What a role means: `roles.<role>.meaning` of `annotation_vocab.yaml` (spec §4.3). */
export const ROLE_MEANINGS: Readonly<Record<AnnotationRole, string>> = {
  scaffold_biosynthesis: 'builds the core scaffold (core enzymes and RiPP precursors)',
  tailoring: 'modifies the scaffold',
  precursor_biosynthesis: 'makes a building block the scaffold enzyme uses',
  activation_processing: 'activates an enzyme or processes a precursor',
  transport: 'moves the product or an intermediate',
  regulation: 'pathway-specific or global regulator (P12)',
  resistance_immunity: 'self-resistance (P6)',
  other_enzymatic: 'an enzymatic class with no biosynthetic role above',
  starship_machinery: 'the starfish candidate captain gene only (decision 36, P5)',
  te_derived: 'a transposable-element-derived gene',
  housekeeping_likely: 'a primary-metabolism gene at a BGC edge (P4)',
  unknown_conserved: 'has a family or orthology assignment but no class that gives a role',
  unknown: 'no informative evidence (level E5)',
};

/** The MIBiG gene-function categories of a role: `roles.<role>.mibig` of `annotation_vocab.yaml` (`[]`: a FunSuite role). */
export const ROLE_MIBIG_CATEGORIES: Readonly<Record<AnnotationRole, readonly string[]>> = {
  scaffold_biosynthesis: ['Scaffold biosynthesis', 'Precursor'],
  tailoring: ['Tailoring'],
  precursor_biosynthesis: ['Precursor biosynthesis'],
  activation_processing: ['Activation / processing', 'Maturation'],
  transport: ['Transport'],
  regulation: ['Regulation'],
  resistance_immunity: ['Resistance/immunity'],
  other_enzymatic: ['Other'],
  starship_machinery: [],
  te_derived: [],
  housekeeping_likely: [],
  unknown_conserved: [],
  unknown: [],
};

/** The five levels, E1 the strongest (spec §5, decision 38). */
export const EVIDENCE_LEVELS: readonly EvidenceLevel[] = ['E1', 'E2', 'E3', 'E4', 'E5'];

/** A level's name: `levels.<level>.name` of `annotation_vocab.yaml`. */
export const LEVEL_NAMES: Readonly<Record<EvidenceLevel, string>> = {
  E1: 'Characterized reference, integrity competent',
  E2: 'Specialized classifier or curated model, catalytic site verified',
  E3: 'Family from sequence models or orthology',
  E4: 'ML, structural or heuristic only',
  E5: 'Nothing informative',
};

/** A level's definition: `levels.<level>.definition` of `annotation_vocab.yaml`. */
export const LEVEL_DEFINITIONS: Readonly<Record<EvidenceLevel, string>> = {
  E1: 'A ref_hit to an experimentally characterized protein at the identity and coverages of spec §5 (a P450 at identity 0.70, P1), class-consistent, integrity competent or not_applicable. The only path to a reaction_class.',
  E2: 'A family or subfamily from a specialized classifier or curated model and integrity competent for that family.',
  E3: 'A domain or family assignment, a ref_hit that misses E1 at identity of at least 0.30, or a TF known-ortholog match (never E2).',
  E4: "Evidence only from ML predictors, structural similarity, FunSuite heuristics, antiSMASH's bacterial-trained predictions, the unconfirmed fungal SM library, or a ref_hit under 0.30 identity.",
  E5: 'No row, or only rows that never inform a role (antiSMASH TTA codons, identity labels).',
};

/** The integrity values of `annotation_vocab.yaml`, in its order (spec §4.4). */
export const INTEGRITY_STATUSES: readonly IntegrityStatus[] = ['competent', 'degraded', 'truncated_model', 'not_assessed', 'not_applicable'];

/** Whether a value is a verdict on the family's residues: `integrity.<value>.assessed` (the denominator of the integrity fraction). */
export const INTEGRITY_ASSESSED: Readonly<Record<IntegrityStatus, boolean>> = {
  competent: true,
  degraded: true,
  truncated_model: true,
  not_assessed: false,
  not_applicable: false,
};

/** What an integrity value means: the parenthesis after it in spec §4.4 (up to its first `;`). */
export const INTEGRITY_MEANINGS: Readonly<Record<IntegrityStatus, string>> = {
  competent: 'every essential residue present',
  degraded: 'at least one essential residue lost',
  truncated_model: 'the alignment covers less than 70 % of the model',
  not_assessed: 'no residue rule for the family, or no alignment',
  not_applicable: 'not an enzyme family',
};

/** Spec §4.4's caution, shown beside a `degraded` gene (P9: a non-catalytic partner is possible). */
export const DEGRADED_NOTE =
  'degraded does not mean nonfunctional: non-catalytic partners exist (the viriditoxin dirigent-like α/β-hydrolase VdtD lacks its catalytic serine; P9).';

/** The six flags of `annotation_vocab.yaml`, in its order (spec §4.5). */
export const FLAG_NAMES: readonly AnnotationFlagName[] = [
  'no_usable_translation',
  'housekeeping_candidate',
  'dirigent_like_candidate',
  'core_ml_only',
  'core_disagreement',
  'membership_support_weak',
];

/** The rule that sets each flag: `flags.<flag>.set_by` of `annotation_vocab.yaml`. */
export const FLAG_SET_BY: Readonly<Record<AnnotationFlagName, string>> = {
  no_usable_translation: '§1.5',
  housekeeping_candidate: 'P4',
  dirigent_like_candidate: 'P9',
  core_ml_only: 'P10',
  core_disagreement: 'P10',
  membership_support_weak: 'P13',
};

/** Each evidence class with its ECO term (`evidence_classes` of `annotation_vocab.yaml`, ECO release 2026-07-10). */
export const EVIDENCE_CLASS_ECO: Readonly<Record<EvidenceClass, { id: string; label: string }>> = {
  sequence_model_match: { id: 'ECO:0000256', label: 'match to sequence model evidence used in automatic assertion' },
  sequence_similarity: { id: 'ECO:0000249', label: 'sequence similarity evidence used in automatic assertion' },
  orthology_transfer: { id: 'ECO:0000265', label: 'sequence orthology evidence used in automatic assertion' },
  structural_similarity: { id: 'ECO:0007194', label: 'structural similarity evidence used in automatic assertion' },
  ml_prediction: { id: 'ECO:0008004', label: 'machine learning method evidence used in automatic assertion' },
  rule_based_inference: { id: 'ECO:0000363', label: 'computational inference used in automatic assertion' },
  imported_tool_output: { id: 'ECO:0000313', label: 'imported information used in automatic assertion' },
  genomic_context: { id: 'ECO:0007327', label: 'genomic context evidence used in automatic assertion' },
};

/**
 * The annotators of `annotation_vocab.yaml` that write evidence, in its order (reconciliation, the last entry, writes none).
 * `cupp` (T339) is opt-in: a run that did not ask for it lists it among the annotators not run.
 */
export const ANNOTATORS: readonly string[] = [
  'antismash_harvest',
  'interproscan_ingest',
  'context_ingest',
  'reference_homology',
  'eggnog_mapper',
  'dbcan',
  'cupp',
  'merops',
  'tcdb',
  'localization',
  'transcription_factors',
  'catalytic_integrity',
  'p450',
];

/** The one component that writes the summaries (`reconciliation: true` in the vocabulary). */
export const RECONCILE_ANNOTATOR = 'annotation_reconcile';

/** The title of each policy: the bold words of its item in spec §6.2, its final full stop left out. */
export const POLICY_TITLES: Readonly<Record<string, string>> = {
  P1: 'Sequence similarity is family evidence',
  P2: 'Structural hits',
  P3: 'ML-only evidence never sets a role alone',
  P4: 'Primary-metabolism filter (fixed)',
  P5: 'Captain precedence',
  P6: 'Resistance',
  P7: 'Transporter consistency',
  P8: 'CAZy labels never override SM oxidoreductase classes',
  P9: 'Dirigent-like partners',
  P10: 'Core calls',
  P11: 'Unconfirmed sources',
  P12: 'Transcription factors (fixed)',
  P13: 'Membership support',
  P14: 'Declared overlaps are counted once',
  P15: 'Bacterial-only outputs never set a role (fixed)',
  P16: 'Levels exactly as §5',
};

/** A protein class's words: `label` of each class of `resources/annotation_class_map.yaml` (`protein_class` is its `id`). */
export const CLASS_LABELS: Readonly<Record<string, string>> = {
  starship_captain: 'candidate Starship captain (tyrosine recombinase)',
  polyketide_synthase: 'type I polyketide synthase',
  type_iii_polyketide_synthase: 'type III polyketide synthase',
  nonribosomal_peptide_synthetase: 'nonribosomal peptide synthetase',
  nrps_like: 'NRPS-like enzyme (adenylation and thiolation domains)',
  terpene_cyclase: 'terpene cyclase',
  dmats_prenyltransferase: 'dimethylallyl tryptophan synthase-type prenyltransferase',
  isocyanide_synthase: 'isocyanide synthase',
  transposable_element: 'transposable-element-derived protein (transposase, integrase or reverse transcriptase)',
  cytochrome_p450: 'cytochrome P450',
  fad_monooxygenase: 'FAD-dependent monooxygenase',
  vao_bbe_flavin_oxidase: 'flavin oxidase of the vanillyl-alcohol oxidase / berberine bridge enzyme family',
  gmc_oxidoreductase: 'GMC oxidoreductase',
  multicopper_oxidase: 'multicopper oxidase',
  non_heme_iron_oxygenase: 'non-heme iron, 2-oxoglutarate-dependent oxygenase',
  halogenase: 'flavin-dependent halogenase',
  methyltransferase: 'SAM-dependent methyltransferase',
  acyltransferase: 'acyltransferase',
  glycosyltransferase: 'glycosyltransferase',
  glutathione_s_transferase: 'glutathione S-transferase',
  short_chain_dehydrogenase: 'short-chain dehydrogenase/reductase',
  medium_chain_dehydrogenase: 'medium-chain dehydrogenase/reductase',
  aldo_keto_reductase: 'aldo/keto reductase',
  flavin_amine_oxidase: 'FAD-dependent amine or amino-acid oxidase',
  ustya_family_oxidase: 'UstYa-family (DUF3328) oxidase',
  alpha_beta_hydrolase: 'alpha/beta hydrolase',
  ubia_prenyltransferase: 'UbiA-family prenyltransferase',
  polyprenyl_diphosphate_synthase: 'polyprenyl diphosphate synthase',
  phosphopantetheinyl_transferase: "4'-phosphopantetheinyl transferase",
  transcription_factor: 'transcription factor',
  mfs_transporter: 'major facilitator superfamily transporter',
  abc_transporter: 'ABC transporter',
  secondary_transporter: 'membrane transporter (permease, channel or cation efflux)',
  p_type_atpase: 'P-type ATPase',
  adenylate_forming_enzyme: 'adenylate-forming enzyme (AMP-binding, no thiolation domain)',
  plp_dependent_enzyme: "pyridoxal 5'-phosphate-dependent enzyme",
  atp_grasp_enzyme: 'ATP-grasp enzyme',
  peptidase: 'peptidase',
  carbohydrate_active_enzyme: 'carbohydrate-active enzyme (glycoside hydrolase, carbohydrate esterase or polysaccharide lyase)',
  cazy_auxiliary_activity: 'CAZy auxiliary-activity enzyme',
  tcdb_transport_system: 'transport system (TCDB family)',
  tcdb_accessory_factor: 'accessory factor of a transport system (TCDB class 8)',
};

// ---------------------------------------------------------------------------------------------------------------------
// The page's own sentences (fixed; each says what is or is not in the dataset, never a finding)
// ---------------------------------------------------------------------------------------------------------------------

const STEP = stepTitle(BGC_ANNOTATE);
const BESIDE = stepTitle(CHEMICAL_STRUCTURE);

/** The command that runs the step on a sample (the CLI's positional argument is the sample's results directory). */
export const BGC_ANNOTATE_COMMAND = 'funsuite bgc-annotate results/<sample>';

/** A BGC with no summary in the loaded dataset (`annotation` null or absent): the cases in which the server's merge leaves it so. */
export const ANNOTATION_NOT_IN_DATASET = `The loaded dataset holds no ${STEP} summary for this cluster: ${STEP} has not run on this sample (it runs beside ${BESIDE}, so it may still be running), its run made no summary, or its report was written for another BGC Mining result and was not merged.`;

/** A summary of a run that ran no annotator (`tools_run` is `[]`): the report's own state `no_annotator_run`. */
export const ANNOTATION_NO_ANNOTATOR = `${STEP} ran no annotator on this sample, so nothing was annotated: its report gives every gene of this cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.`;

/**
 * The same two states for the whole sample, on the step page (T351): no cluster of the dataset has a summary, and every summary is
 * of a run that ran no annotator. Written out in full, as the two above are (the component scan harvests each sentence from its
 * literal), and `annotationRecord.test.mjs` pins all four word for word.
 */
export const ANNOTATION_NONE_IN_DATASET = `The loaded dataset holds no ${STEP} summary for any cluster: ${STEP} has not run on this sample (it runs beside ${BESIDE}, so it may still be running), its run made no summary, or its report was written for another BGC Mining result and was not merged.`;
export const ANNOTATION_NO_ANNOTATOR_ANY = `${STEP} ran no annotator on this sample, so nothing was annotated: its report gives every gene of every cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.`;

/** A gene the BGC's summary does not list, or with no summary of its own, while the BGC has one. */
export const GENE_NOT_IN_SUMMARY = `${STEP}'s summary of this cluster does not list this gene: its report was written for another BGC Mining result. Re-run ${STEP} on this sample.`;

/** Where a gene's evidence rows are: the dataset carries their ids, not the rows. */
export const GENE_ROWS_NOT_SENT = `A gene's evidence rows are not sent to this page: they are in bgc_annotate/evidence/<annotator>.tsv of the sample's results, one row per feature, under these evidence ids.`;

/** A BGC summary without its BGC-level rows in the dataset (card T350 may serve them per BGC). */
export const CONTEXT_ROWS_NOT_IN_DATASET = `The loaded dataset does not carry this cluster's BGC-level evidence rows: they are in bgc_annotate/evidence/<annotator>.bgc.tsv of the sample's results.`;

/** A BGC summary whose BGC-level rows are recorded as none. */
export const CONTEXT_ROWS_NONE = `${STEP} recorded no BGC-level evidence row for this cluster.`;

/** A gene no annotator searched (its `tools_run` is `[]`). */
export const GENE_NOT_SEARCHED = 'No annotator searched this gene.';

// ---------------------------------------------------------------------------------------------------------------------
// Words
// ---------------------------------------------------------------------------------------------------------------------

const isRole = (value: unknown): value is AnnotationRole => typeof value === 'string' && (ANNOTATION_ROLES as readonly string[]).includes(value);
const isLevel = (value: unknown): value is EvidenceLevel => typeof value === 'string' && (EVIDENCE_LEVELS as readonly string[]).includes(value);
const isIntegrity = (value: unknown): value is IntegrityStatus =>
  typeof value === 'string' && (INTEGRITY_STATUSES as readonly string[]).includes(value);
const isFlag = (value: unknown): value is AnnotationFlagName => typeof value === 'string' && (FLAG_NAMES as readonly string[]).includes(value);
const isEvidenceClass = (value: unknown): value is EvidenceClass => typeof value === 'string' && value in EVIDENCE_CLASS_ECO;
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const strings = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const count = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** A role in the summaries' words; a role the vocabulary does not know is printed as recorded. */
export const roleWord = (role: string): string => (isRole(role) ? ROLE_WORDS[role] : role);

/** `E3: Family from sequence models or orthology`; an unknown level as recorded. */
export const levelWord = (level: string): string => (isLevel(level) ? `${level}: ${LEVEL_NAMES[level]}` : level);

/** An integrity value as written, its underscores read as spaces (`truncated_model` is "truncated model"). */
export const integrityWord = (value: string): string => value.split('_').join(' ');

/** A protein class by its label in the class map; an id the map does not hold is printed as recorded. */
export const classWord = (id: string): string => CLASS_LABELS[id] ?? id;

/** `P13: Membership support`; a policy the spec does not list as recorded. */
export const policyWord = (policy: string): string => (POLICY_TITLES[policy] ? `${policy}: ${POLICY_TITLES[policy]}` : policy);

/** A fraction of genes as a percentage with its parts (`3 of 4 genes (75 %)`). */
export function fractionWords(fraction: number, part: number, whole: number): string {
  return `${part} of ${whole} gene${whole === 1 ? '' : 's'} (${Math.round(fraction * 100)} %)`;
}

// ---------------------------------------------------------------------------------------------------------------------
// The evidence rows the dataset holds (a BGC's own `context_rows`)
// ---------------------------------------------------------------------------------------------------------------------

/** One evidence row as the drawer shows it: every value the row's own, none invented. */
export interface EvidenceRowView {
  evidenceId: string;
  annotator: string;
  tool: string;
  toolVersion: string;
  method: string;
  /** `MIBiG 4.0`: the database searched and its release, or null when the row names none. */
  database: string | null;
  featureType: string;
  featureId: string;
  label: string | null;
  levelHint: string;
  levelHintName: string | null;
  evidenceClass: string;
  ecoId: string | null;
  /** `131,871–131,886 on the genome` / `12–340 on the protein`, or null when the row records no position. */
  position: string | null;
  /** `20.83 (pwm_score)`, or null when the row records no score. */
  score: string | null;
}

/** The rows of one annotator and feature type, in the order the report keeps them. */
export interface EvidenceRowGroup {
  annotator: string;
  featureType: string;
  rows: EvidenceRowView[];
}

export type ContextRowsView =
  | { state: 'not_in_dataset'; note: string }
  | { state: 'none'; note: string }
  | { state: 'rows'; total: number; groups: EvidenceRowGroup[] };

const fmt = (value: number): string => (Number.isInteger(value) ? value.toLocaleString('en-US') : Number(value.toPrecision(4)).toString());

function rowView(row: AnnotationEvidence): EvidenceRowView | null {
  if (!isObject(row)) return null;
  const evidenceId = text(row.evidence_id);
  const annotator = text(row.annotator);
  if (!evidenceId || !annotator) return null;
  const start = count(row.q_start);
  const end = count(row.q_end);
  const qualifiers = isObject(row.qualifiers) ? row.qualifiers : {};
  const onGenome = qualifiers.coord_system === 'genome' || text(row.locus_tag) === null;
  const score = count(row.score);
  const dbName = text(row.db_name);
  const dbVersion = text(row.db_version);
  const levelHint = text(row.level_hint) ?? '';
  const evidenceClass = text(row.evidence_class) ?? '';
  return {
    evidenceId,
    annotator,
    tool: text(row.tool) ?? '',
    toolVersion: text(row.tool_version) ?? '',
    method: text(row.method) ?? '',
    database: dbName ? (dbVersion ? `${dbName} ${dbVersion}` : dbName) : null,
    featureType: text(row.feature_type) ?? '',
    featureId: text(row.feature_id) ?? '',
    label: text(row.feature_label),
    levelHint,
    levelHintName: isLevel(levelHint) ? LEVEL_NAMES[levelHint] : null,
    evidenceClass,
    ecoId: isEvidenceClass(evidenceClass) ? EVIDENCE_CLASS_ECO[evidenceClass].id : null,
    position: start !== null && end !== null ? `${fmt(start)}–${fmt(end)} on the ${onGenome ? 'genome' : 'protein'}` : null,
    score: score !== null ? `${fmt(score)}${text(row.score_kind) ? ` (${row.score_kind})` : ''}` : null,
  };
}

/** The annotators' order of the vocabulary, then the feature type: the order the drawer lists the groups in. */
function groupRows(rows: EvidenceRowView[]): EvidenceRowGroup[] {
  const groups = new Map<string, EvidenceRowGroup>();
  for (const row of rows) {
    const key = `${row.annotator}\u0000${row.featureType}`;
    const group = groups.get(key) ?? { annotator: row.annotator, featureType: row.featureType, rows: [] };
    group.rows.push(row);
    groups.set(key, group);
  }
  const rank = (annotator: string) => {
    const at = ANNOTATORS.indexOf(annotator);
    return at < 0 ? ANNOTATORS.length : at;
  };
  return [...groups.values()].sort(
    (a, b) => rank(a.annotator) - rank(b.annotator) || a.annotator.localeCompare(b.annotator) || a.featureType.localeCompare(b.featureType),
  );
}

// ---------------------------------------------------------------------------------------------------------------------
// The BGC's summary
// ---------------------------------------------------------------------------------------------------------------------

/** A list that only one annotator fills: not run (absent from `tools_run`), none found, or the values. */
export type AnnotatorListView = { state: 'not_run'; annotator: string } | { state: 'none' } | { state: 'values'; values: string[] };

export interface CountView<K extends string> {
  key: K;
  word: string;
  count: number;
}

export interface BgcSummaryView {
  bgcId: string;
  genes: number;
  /** The roles that hold at least one gene, in the vocabulary's order. */
  roles: (CountView<AnnotationRole> & { meaning: string })[];
  /** Every level, E1 to E5, with its count (0 for none). */
  levels: CountView<EvidenceLevel>[];
  /** The tailoring genes by protein class (`tailoring_profile`), the most genes first. */
  tailoring: { classId: string; word: string; count: number }[];
  tfFamilies: AnnotatorListView;
  tcFamilies: AnnotatorListView;
  /** Competent over assessed genes; `not_run` when the catalytic-integrity annotator did not run, `none_assessed` when no gene was. */
  integrity:
    | { state: 'not_run' }
    | { state: 'none_assessed' }
    | { state: 'fraction'; fraction: number; parts: { competent: number; assessed: number } | null };
  /** Unknown and unknown-conserved genes over all genes. */
  unknown: { fraction: number; unknown: number; genes: number } | null;
  annotatorsRun: string[];
  /** The vocabulary's annotators that did not run on this cluster (not requested, or failed: the report says which). */
  annotatorsNotRun: string[];
  method: string;
  contextRows: ContextRowsView;
}

export type BgcAnnotationView =
  | { state: 'not_in_dataset'; note: string }
  | { state: 'no_annotator'; note: string; bgcId: string; genes: number; method: string }
  | { state: 'annotated'; summary: BgcSummaryView };

function contextRowsOf(summary: Record<string, unknown>): ContextRowsView {
  if (!('context_rows' in summary) || summary.context_rows === undefined || summary.context_rows === null) {
    return { state: 'not_in_dataset', note: CONTEXT_ROWS_NOT_IN_DATASET };
  }
  const raw = summary.context_rows;
  if (!isObject(raw)) return { state: 'not_in_dataset', note: CONTEXT_ROWS_NOT_IN_DATASET };
  const rows = Object.values(raw)
    .map((row) => rowView(row as AnnotationEvidence))
    .filter((row): row is EvidenceRowView => row !== null);
  if (rows.length === 0) return { state: 'none', note: CONTEXT_ROWS_NONE };
  return { state: 'rows', total: rows.length, groups: groupRows(rows) };
}

const familyList = (values: unknown, annotator: string, run: readonly string[]): AnnotatorListView => {
  if (!run.includes(annotator)) return { state: 'not_run', annotator };
  const list = strings(values);
  return list.length === 0 ? { state: 'none' } : { state: 'values', values: list };
};

/** The BGC's summary as the tab shows it, or why it has none. */
export function bgcAnnotation(bgc?: Pick<ConsolidatedBGC, 'annotation' | 'genes'> | null): BgcAnnotationView {
  const raw: unknown = bgc?.annotation;
  if (!isObject(raw)) return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET };
  const bgcId = text(raw.bgc_id) ?? '';
  const tags = strings(raw.locus_tags);
  const run = strings(raw.tools_run);
  const method = text(raw.method) ?? '';
  if (run.length === 0) return { state: 'no_annotator', note: ANNOTATION_NO_ANNOTATOR, bgcId, genes: tags.length, method };

  const roleCounts = isObject(raw.role_counts) ? raw.role_counts : {};
  const levelCounts = isObject(raw.level_counts) ? raw.level_counts : {};
  const roles = ANNOTATION_ROLES.filter((role) => (count(roleCounts[role]) ?? 0) > 0).map((role) => ({
    key: role,
    word: ROLE_WORDS[role],
    meaning: ROLE_MEANINGS[role],
    count: count(roleCounts[role]) ?? 0,
  }));
  const levels = EVIDENCE_LEVELS.map((level) => ({ key: level, word: LEVEL_NAMES[level], count: count(levelCounts[level]) ?? 0 }));
  const profile = isObject(raw.tailoring_profile) ? raw.tailoring_profile : {};
  const tailoring = Object.entries(profile)
    .map(([classId, n]) => ({ classId, word: classWord(classId), count: count(n) ?? 0 }))
    .filter((entry) => entry.count > 0)
    .sort((a, b) => b.count - a.count || a.classId.localeCompare(b.classId));

  const fraction = count(raw.integrity_fraction);
  let integrity: BgcSummaryView['integrity'];
  if (!run.includes('catalytic_integrity')) integrity = { state: 'not_run' };
  else if (fraction === null) integrity = { state: 'none_assessed' };
  else {
    // the parts, from the gene summaries the merge put on the BGC's genes (the fraction is theirs: data dictionary §8.E)
    // (shown only when they give the recorded fraction: a part that disagrees with the record is never printed beside it)
    const assessed = geneIntegrities(bgc?.genes ?? [], tags).filter((value) => INTEGRITY_ASSESSED[value]);
    const competent = assessed.filter((value) => value === 'competent').length;
    const agrees = assessed.length > 0 && Math.abs(competent / assessed.length - fraction) < 1e-9;
    integrity = { state: 'fraction', fraction, parts: agrees ? { competent, assessed: assessed.length } : null };
  }
  const unknownFraction = count(raw.unknown_fraction);
  const unknownGenes = (count(roleCounts.unknown) ?? 0) + (count(roleCounts.unknown_conserved) ?? 0);

  return {
    state: 'annotated',
    summary: {
      bgcId,
      genes: tags.length,
      roles,
      levels,
      tailoring,
      tfFamilies: familyList(raw.tf_families, 'transcription_factors', run),
      tcFamilies: familyList(raw.tc_families, 'tcdb', run),
      integrity,
      unknown: unknownFraction === null ? null : { fraction: unknownFraction, unknown: unknownGenes, genes: tags.length },
      annotatorsRun: run,
      annotatorsNotRun: ANNOTATORS.filter((name) => !run.includes(name)),
      method,
      contextRows: contextRowsOf(raw),
    },
  };
}

function geneIntegrities(genes: readonly GeneFeature[], tags: readonly string[]): IntegrityStatus[] {
  const out: IntegrityStatus[] = [];
  for (const tag of tags) {
    const gene = genes.find((g) => g.locus_tag === tag);
    const raw: unknown = gene?.annotation;
    if (isObject(raw) && isIntegrity(raw.integrity)) out.push(raw.integrity);
  }
  return out;
}

/** Does the BGC carry a summary of a run in which an annotator ran (`tools_run` not empty)? Cheap: it builds no view. */
export function hasAnnotatorSummary(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): boolean {
  const raw: unknown = bgc?.annotation;
  return isObject(raw) && strings(raw.tools_run).length > 0;
}

// ---------------------------------------------------------------------------------------------------------------------
// The sample's overview: one row per BGC (the step page, T351)
// ---------------------------------------------------------------------------------------------------------------------

/** One cluster on the step page: its summary, or why it has none (the sentences of the BGC page's tab, `bgcAnnotation`). */
export type OverviewRow =
  | { state: 'not_in_dataset'; bgcId: string; consensusClass: string; note: string }
  | { state: 'no_annotator'; bgcId: string; consensusClass: string; note: string }
  | { state: 'annotated'; bgcId: string; consensusClass: string; summary: BgcSummaryView };

/** How many clusters are in each state. */
export interface OverviewCounts {
  clusters: number;
  annotated: number;
  noAnnotator: number;
  notInDataset: number;
}

/**
 * The step page's view of a dataset: why there is nothing to list (every cluster is in the one state without a summary: the
 * page-level sentence, not the cluster-level one), or one row per cluster in the dataset's order. A mix of clusters with and
 * without a summary is rows, each saying its own state. `methods` are the distinct reconciliation methods the summaries record.
 */
export type AnnotationOverview =
  | { state: 'not_in_dataset'; note: string; counts: OverviewCounts }
  | { state: 'no_annotator'; note: string; counts: OverviewCounts }
  | { state: 'rows'; rows: OverviewRow[]; counts: OverviewCounts; methods: string[] };

/** How many clusters are in each state, in words: `9 clusters: 7 with a summary, 2 from a run that ran no annotator.` (a state with none is left out). */
export function overviewWords(counts: OverviewCounts): string {
  const parts = [`${counts.annotated} with a summary`];
  if (counts.noAnnotator > 0) parts.push(`${counts.noAnnotator} from a run that ran no annotator`);
  if (counts.notInDataset > 0) parts.push(`${counts.notInDataset} with no summary in the loaded dataset`);
  return `${counts.clusters} ${counts.clusters === 1 ? 'cluster' : 'clusters'}: ${parts.join(', ')}.`;
}

/** The BGC Annotate summaries of `bgcs`, one row per cluster, in the words of the BGC page's tab. Empty `bgcs` is the caller's case. */
export function annotationOverview(bgcs: readonly Pick<ConsolidatedBGC, 'consolidated_id' | 'consensus_class' | 'annotation' | 'genes'>[]): AnnotationOverview {
  const rows: OverviewRow[] = bgcs.map((bgc) => {
    const view = bgcAnnotation(bgc);
    const head = { bgcId: bgc.consolidated_id, consensusClass: text(bgc.consensus_class) ?? '' };
    if (view.state === 'annotated') return { state: 'annotated', ...head, summary: view.summary };
    return { state: view.state, ...head, note: view.note };
  });
  const counts: OverviewCounts = {
    clusters: rows.length,
    annotated: rows.filter((row) => row.state === 'annotated').length,
    noAnnotator: rows.filter((row) => row.state === 'no_annotator').length,
    notInDataset: rows.filter((row) => row.state === 'not_in_dataset').length,
  };
  if (rows.length > 0 && counts.notInDataset === rows.length) return { state: 'not_in_dataset', note: ANNOTATION_NONE_IN_DATASET, counts };
  if (rows.length > 0 && counts.noAnnotator === rows.length) return { state: 'no_annotator', note: ANNOTATION_NO_ANNOTATOR_ANY, counts };
  const summaries = rows.flatMap((row) => (row.state === 'annotated' ? [row.summary] : []));
  const methods = [...new Set(summaries.map((summary) => summary.method).filter((method) => method !== ''))];
  return { state: 'rows', rows, counts, methods };
}

// ---------------------------------------------------------------------------------------------------------------------
// A gene's summary
// ---------------------------------------------------------------------------------------------------------------------

export interface FlagView {
  flag: string;
  setBy: string | null;
  setByWords: string | null;
  reason: string | null;
  evidenceIds: string[];
}

export interface ConflictView {
  policy: string;
  policyWords: string;
  note: string;
  evidenceIds: string[];
}

/** A value only one annotator sets: not run on the gene, recorded as none, or the value. */
export type OneAnnotatorValue<T> = { state: 'not_run'; annotator: string } | { state: 'none' } | { state: 'value'; value: T };

export interface GeneSummaryView {
  locusTag: string;
  proteinId: string | null;
  role: string;
  roleWord: string;
  roleMeaning: string | null;
  roleMibig: readonly string[];
  level: string;
  levelName: string | null;
  levelDefinition: string | null;
  classId: string | null;
  classWord: string | null;
  subclass: string | null;
  reactionClass: string | null;
  ec: string[];
  integrity: OneAnnotatorValue<{ status: string; word: string; meaning: string | null; assessed: boolean | null; degraded: boolean }>;
  localization: OneAnnotatorValue<string>;
  tmCount: OneAnnotatorValue<number>;
  flags: FlagView[];
  conflicts: ConflictView[];
  /** The reason of the `no_usable_translation` flag: no annotator ran on the gene. */
  noTranslation: string | null;
  evidenceIds: string[];
  /** The annotators that searched the gene (listed with no row: searched, no hit). */
  searched: string[];
  /** Annotators that ran on this cluster but not on this gene. */
  notSearched: string[];
  /** The vocabulary's annotators that did not run on this cluster at all. */
  notRun: string[];
  summary: string;
  method: string;
}

export type GeneAnnotationView =
  | { state: 'not_in_dataset'; note: string }
  | { state: 'no_annotator'; note: string }
  | { state: 'not_in_summary'; note: string }
  | { state: 'annotated'; gene: GeneSummaryView };

function geneSummary(raw: Record<string, unknown>, bgcRun: readonly string[]): GeneSummaryView {
  const searched = strings(raw.tools_run);
  const role = text(raw.role) ?? '';
  const level = text(raw.level) ?? '';
  const classId = text(raw.protein_class);
  const flags: FlagView[] = (Array.isArray(raw.flags) ? raw.flags : []).filter(isObject).map((entry) => {
    const flag = text(entry.flag) ?? '';
    const setBy = isFlag(flag) ? FLAG_SET_BY[flag] : null;
    return {
      flag,
      setBy,
      setByWords: setBy === null ? null : POLICY_TITLES[setBy] ? policyWord(setBy) : setBy,
      reason: text(entry.reason),
      evidenceIds: strings(entry.evidence_ids),
    };
  });
  const conflicts: ConflictView[] = (Array.isArray(raw.conflicts) ? raw.conflicts : []).filter(isObject).map((entry) => {
    const policy = text(entry.policy) ?? '';
    return { policy, policyWords: policyWord(policy), note: text(entry.note) ?? '', evidenceIds: strings(entry.evidence_ids) };
  });

  let integrity: GeneSummaryView['integrity'];
  const integrityValue = text(raw.integrity);
  if (integrityValue === null) integrity = searched.includes('catalytic_integrity') ? { state: 'none' } : { state: 'not_run', annotator: 'catalytic_integrity' };
  else
    integrity = {
      state: 'value',
      value: {
        status: integrityValue,
        word: integrityWord(integrityValue),
        meaning: isIntegrity(integrityValue) ? INTEGRITY_MEANINGS[integrityValue] : null,
        assessed: isIntegrity(integrityValue) ? INTEGRITY_ASSESSED[integrityValue] : null,
        degraded: integrityValue === 'degraded',
      },
    };
  const localizationValue = text(raw.localization);
  const localization: GeneSummaryView['localization'] =
    localizationValue !== null
      ? { state: 'value', value: localizationValue }
      : searched.includes('localization')
        ? { state: 'none' }
        : { state: 'not_run', annotator: 'localization' };
  const tm = count(raw.tm_count);
  const tmCount: GeneSummaryView['tmCount'] =
    tm !== null ? { state: 'value', value: tm } : searched.includes('localization') ? { state: 'none' } : { state: 'not_run', annotator: 'localization' };

  return {
    locusTag: text(raw.locus_tag) ?? '',
    proteinId: text(raw.protein_id),
    role,
    roleWord: roleWord(role),
    roleMeaning: isRole(role) ? ROLE_MEANINGS[role] : null,
    roleMibig: isRole(role) ? ROLE_MIBIG_CATEGORIES[role] : [],
    level,
    levelName: isLevel(level) ? LEVEL_NAMES[level] : null,
    levelDefinition: isLevel(level) ? LEVEL_DEFINITIONS[level] : null,
    classId,
    classWord: classId === null ? null : classWord(classId),
    subclass: text(raw.subclass),
    reactionClass: text(raw.reaction_class),
    ec: strings(raw.ec),
    integrity,
    localization,
    tmCount,
    flags,
    conflicts,
    noTranslation: flags.find((flag) => flag.flag === 'no_usable_translation')?.reason ?? null,
    evidenceIds: strings(raw.evidence_ids),
    searched,
    notSearched: bgcRun.filter((name) => !searched.includes(name)),
    notRun: ANNOTATORS.filter((name) => !bgcRun.includes(name)),
    summary: text(raw.summary) ?? '',
    method: text(raw.method) ?? '',
  };
}

/** One gene of `bgc` as the tab, the gene panel and the drawer show it (and `geneColour.ts` `geneRole` reads its role), or why it has no summary. */
export function geneAnnotation(
  gene: Pick<GeneFeature, 'locus_tag' | 'annotation'>,
  bgc?: Pick<ConsolidatedBGC, 'annotation'> | null,
): GeneAnnotationView {
  const bgcRaw: unknown = bgc?.annotation;
  if (!isObject(bgcRaw)) return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET };
  const bgcRun = strings(bgcRaw.tools_run);
  if (bgcRun.length === 0) return { state: 'no_annotator', note: ANNOTATION_NO_ANNOTATOR };
  const raw: unknown = gene.annotation;
  if (!isObject(raw) || !strings(bgcRaw.locus_tags).includes(gene.locus_tag)) return { state: 'not_in_summary', note: GENE_NOT_IN_SUMMARY };
  return { state: 'annotated', gene: geneSummary(raw, bgcRun) };
}

/** A gene's evidence ids, split into the rows the dataset holds (a BGC row of `context_rows`) and the ids whose rows it does not. */
export function evidenceRowsOf(ids: readonly string[], rows: ContextRowsView): { shown: EvidenceRowView[]; notSent: string[] } {
  const byId = new Map<string, EvidenceRowView>();
  if (rows.state === 'rows') for (const group of rows.groups) for (const row of group.rows) byId.set(row.evidenceId, row);
  const shown: EvidenceRowView[] = [];
  const notSent: string[] = [];
  for (const id of ids) {
    const row = byId.get(id);
    if (row) shown.push(row);
    else notSent.push(id);
  }
  return { shown, notSent };
}
