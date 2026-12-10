import type {
  AnnotationEvidence,
  AnnotationFlagName,
  AnnotationRole,
  ConsolidatedBGC,
  CuratedMatchLabel,
  CuratedPositionBasis,
  EvidenceClass,
  EvidenceLevel,
  GeneFeature,
  IntegrityKind,
  IntegrityVerdictSource,
  IntegrityStatus,
  OutsideBgcGene,
  SecretionClass,
  SecretionReason,
  VirulenceAssociation,
  VirulenceEvidenceKind,
} from '../types/bgc';
import type { CaptainWords } from './captainOrientation.ts';
import { HOST_CONTEXT_WORDS, readHostContext } from './hostContext.ts';
import { NO_PRODUCT_RECORDED } from './geneProduct.ts';
import { collinearityView, curatedPairs, type CollinearityState, type CuratedPairsView } from './syntenyPairs.ts';
import { BGC_ANNOTATE, BGC_MINING, CHEMICAL_STRUCTURE, stepTitle } from './steps.ts';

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
 *   BGC-level rows: loading, refused by the server (its words), recorded as none, or not askable (a dataset opened from a file).
 * - THE BGC-LEVEL EVIDENCE ROWS are not in the dataset (T350, decision 42: `BGC_ANNOTATION_NOT_IN_DATASET`, 70 % of the bytes of
 *   the NC_007199.1 dataset): the page asks `GET /api/results/annotation-context` for the BGC it shows (`utils/useBgcContextRows.ts`
 *   through `services/api.ts`) and this file words the answer (`contextRowsFromResponse`). A dataset written before T350 may still
 *   carry them inline (`inlineContextRows`), and then nothing is asked.
 * - THE EVIDENCE ROWS of a gene are not in the dataset either (the rows are `bgc_annotate/evidence/<annotator>.tsv`, T352, decision
 *   42): when a gene's evidence is opened the page asks `GET /api/results/annotation-evidence` for the rows behind the summaries of the
 *   BGC's genes (`utils/useBgcGeneEvidenceRows.ts` through `services/api.ts`) and this file words the answer
 *   (`geneEvidenceFromResponse`, `geneEvidenceOf`): loading, the server's refusal, "opened from a file", or the rows the gene's
 *   `evidence_ids` name, each with tool, version, method, level hint and qualifiers, and the ids the tables hold no row for, said
 *   apart (never a row invented for them).
 *
 * - A GENE'S PRODUCT (T509, T475, T476): the input file's label is an identity label and BGC Annotate keeps an informative one verbatim
 *   (`product_source` `input_annotation`); FunSuite names only the rest (`funsuite:<rung>`), else the placeholder is FunSuite's word
 *   (`none`). `geneProduct` gives the product shown, where it comes from and the name FunSuite predicts beside an input-kept one, worded
 *   by what the producer recorded; a gene written before T475 is `not_recorded` and shows the input's label as the views always did.
 *   The one place that reads the product fields (`frontendGuidelines.test.mjs`, T310 and T281 scans).
 *
 * Pure: types and the step catalogue only are imported, so `annotationRecord.test.mjs` runs it without a browser.
 */

// ---------------------------------------------------------------------------------------------------------------------
// Mirrors of the producer's files (each checked against its file by annotationRecord.test.mjs)
// ---------------------------------------------------------------------------------------------------------------------

/** The 20 roles of `annotation_vocab.yaml`, in its order (decision 38's thirteen, then T826's seven). */
export const ANNOTATION_ROLES: readonly AnnotationRole[] = [
  'scaffold_biosynthesis',
  'tailoring',
  'precursor_biosynthesis',
  'activation_processing',
  'transport',
  'regulation',
  'resistance_immunity',
  'other_enzymatic',
  'signaling',
  'nonself_recognition',
  'meiotic_drive',
  'virulence',
  'stress_resistance',
  'dna_chromatin',
  'other_cellular',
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
  signaling: 'Signaling',
  nonself_recognition: 'Nonself recognition',
  meiotic_drive: 'Meiotic drive',
  virulence: 'Virulence',
  stress_resistance: 'Stress resistance',
  dna_chromatin: 'DNA and chromatin',
  other_cellular: 'Other cellular',
  starship_machinery: 'Starship machinery (starfish family)',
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
  other_enzymatic: 'an enzyme with no biosynthetic role above: an enzymatic class that gives none, or enzyme evidence with no class (P20)',
  signaling: 'a protein kinase (serine/threonine, tyrosine or histidine kinase)',
  nonself_recognition: 'an NLR-like, heterokaryon-incompatibility (HET) or HeLo / prion-forming-domain protein, or a gene whose curated reference documents heterokaryon incompatibility',
  meiotic_drive: 'a spore-killer (SPOK) protein',
  virulence: 'a gene whose virulence association is supported by a curated virulence family or a near-identical PHI-base reference (P19)',
  stress_resistance: "a protein that detoxifies or sequesters a toxic compound (arsenic, formaldehyde, a heavy metal), not self-resistance to the cluster's own product; a pump that exports one is a transporter (transport)",
  dna_chromatin: 'a chromatin or DNA-maintenance protein (histone modification and reading, DNA repair and replication)',
  other_cellular: 'a protein of known cellular function that fits no role above: a non-enzyme with a characterized reference or an assigned KEGG ortholog, or a protein of a family the class map names (a chaperone, a dynamin-like GTPase, a cyclin, an endosulfine)',
  starship_machinery: "the genes of starfish's six gene families on a Starship sequence (the YR captain family, DUF3723, FRE, MYB, NLR and PLP; decisions 36 and 72, P5)",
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
  signaling: [],
  nonself_recognition: [],
  meiotic_drive: [],
  virulence: [],
  stress_resistance: [],
  dna_chromatin: [],
  other_cellular: [],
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
  E1: 'Characterized reference, no catalytic site lost',
  E2: 'Specialized classifier or curated model, catalytic site verified',
  E3: 'Family from sequence models or orthology',
  E4: 'ML, structural or heuristic only',
  E5: 'Nothing informative',
};

/** A level's definition: `levels.<level>.definition` of `annotation_vocab.yaml`. */
export const LEVEL_DEFINITIONS: Readonly<Record<EvidenceLevel, string>> = {
  E1: 'A ref_hit to a protein with experimental evidence of its function at the identity and coverages of spec §5 (a P450 at identity 0.70, P1), class-consistent, and no catalytic domain of the gene degraded (since T438 an integrity that is not assessed or not applicable does not block it). The only path to a reaction_class, which transfers only from a shown activity (a phenotype or pathway experiment gives the level and no reaction class, EC number or name; a localisation experiment alone gives no level).',
  E2: 'A family or subfamily from a specialized classifier or curated model and integrity competent for that family.',
  E3: 'A domain or family assignment, a ref_hit that misses E1 at identity of at least 0.30, or a TF known-ortholog match (never E2).',
  E4: "Evidence only from ML predictors, structural similarity, FunSuite heuristics, antiSMASH's bacterial-trained predictions, the unconfirmed fungal SM library, a ref_hit under 0.30 identity, or a CAZy family only one dbCAN profile method names (T399).",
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

/** What an integrity value means: the parenthesis after it in spec §4.4 (up to its first `;`). Since T820 `not_assessed` is a gene with a protein class and no rule for its domains, `not_applicable` a gene with neither. */
export const INTEGRITY_MEANINGS: Readonly<Record<IntegrityStatus, string>> = {
  competent: 'every essential residue present',
  degraded: 'at least one essential residue lost',
  truncated_model: 'the alignment covers less than 70 % of the model',
  not_assessed: 'the gene has a protein class and no rule covers its domains, or no alignment',
  not_applicable: 'the gene has no protein class and no domain a rule covers, so no check applies',
};

/** The two kinds of integrity check (T820), in the order of `integrity_kinds` of `annotation_vocab.yaml` (spec §4.4). */
export const INTEGRITY_KINDS: readonly IntegrityKind[] = ['catalytic', 'domain'];

/** What each kind is called: `integrity_kinds.<kind>.label` of `annotation_vocab.yaml`. */
export const INTEGRITY_KIND_LABELS: Readonly<Record<IntegrityKind, string>> = {
  catalytic: 'Catalytic integrity',
  domain: 'Domain integrity',
};

/** The name of the feature, and the title of a verdict whose record names no kind (a report written before T820): the kind is never inferred. */
export const INTEGRITY_CHECK_TITLE = 'Integrity check';
/** Where a verdict comes from (T824, `IntegrityVerdictSource` of models.py, in its order), in words; `pirsr` is positive only. */
export const INTEGRITY_SOURCES: readonly IntegrityVerdictSource[] = ['residue_rule', 'antismash_asf', 'starship_component', 'pirsr'];
export const INTEGRITY_SOURCE_WORDS: Readonly<Record<IntegrityVerdictSource, string>> = {
  residue_rule: 'a FunSuite residue rule',
  antismash_asf: "antiSMASH's active-site finder",
  starship_component: "the Starship component's recorded state",
  pirsr: "InterProScan's PIRSR rule (positive only: it reports no loss)",
};
const isIntegritySource = (value: unknown): value is IntegrityVerdictSource => typeof value === 'string' && (INTEGRITY_SOURCES as readonly string[]).includes(value);

/** The eighteen flags of `annotation_vocab.yaml`, in its order (spec §4.5). */
export const FLAG_NAMES: readonly AnnotationFlagName[] = [
  'no_usable_translation',
  'housekeeping_candidate',
  'dirigent_like_candidate',
  'core_ml_only',
  'core_disagreement',
  'core_or_tailoring_ambiguous',
  'membership_support_weak',
  'tm_unchecked',
  'tf_without_dbd_check_gene_model',
  'possible_split_tf',
  'dbd_motif_noncanonical',
  'possible_fused_gene_model',
  'tm_topology_not_assessed',
  'transport_role_withheld',
  'e1_without_integrity_check',
  'e1_truncated_integrity',
  'e1_degraded_as_reference',
  'structure_te_like',
];

/** The rule that sets each flag: `flags.<flag>.set_by` of `annotation_vocab.yaml`. */
export const FLAG_SET_BY: Readonly<Record<AnnotationFlagName, string>> = {
  no_usable_translation: '§1.5',
  housekeeping_candidate: 'P4',
  dirigent_like_candidate: 'P9',
  core_ml_only: 'P10',
  core_disagreement: 'P10',
  core_or_tailoring_ambiguous: 'P10',
  membership_support_weak: 'P13',
  tm_unchecked: 'P7',
  tf_without_dbd_check_gene_model: 'P12',
  possible_split_tf: 'P12',
  dbd_motif_noncanonical: 'P12',
  possible_fused_gene_model: '§6.1',
  tm_topology_not_assessed: 'P7',
  transport_role_withheld: 'P7',
  e1_without_integrity_check: 'P16',
  e1_truncated_integrity: 'P16',
  e1_degraded_as_reference: 'P16',
  structure_te_like: 'P2',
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
 * `cupp` (T339) and `structure_search` (T287 split (b)) are opt-in: a run that did not ask for one lists it among the annotators not run. `ec_predictor_hitec` (T471) is
 * a default annotator a run can turn off (`--no-hitec`): a report written before it lists it among the annotators not recorded. `contp` (T540)
 * is the same (`--no-contp`). `curated_match` (T600) is a default annotator with no switch: a report written before it lists it among the annotators not recorded.
 * `virulence_families` (T680) is the same (no switch; host-gated for its plant track, which it records as a tool run).
 * `phibase` (T679) is the same (no switch; the host context chooses its partitions). `effector_predict` (T682) is the same (no switch; it runs only under host context plant or both and records
 * itself not requested, with the reason, under any other). `funvfpred` (T683) is the same for the animal track (host context animal or both).
 */
export const ANNOTATORS: readonly string[] = [
  'antismash_harvest',
  'interproscan_ingest',
  'context_ingest',
  'reference_homology',
  'eggnog_mapper',
  'kofamscan',
  'dbcan',
  'cupp',
  'merops',
  'tcdb',
  'localization',
  'transcription_factors',
  'catalytic_integrity',
  'p450',
  'ec_predictor_hitec',
  'contp',
  'phibase',
  'virulence_families',
  'effector_predict',
  // T831: LOCALIZER, host-gated to a plant host like `effector_predict`; the vocabulary places it after that annotator and before `funvfpred`
  'host_localization',
  'funvfpred',
  'self_resistance',
  'structure_search',
  'curated_match',
];

/** The one component that writes the summaries (`reconciliation: true` in the vocabulary). */
export const RECONCILE_ANNOTATOR = 'annotation_reconcile';

/** The title of each policy: the bold words of its item in spec §6.2, its final full stop left out. */
export const POLICY_TITLES: Readonly<Record<string, string>> = {
  P1: 'Sequence similarity is family evidence',
  P2: 'Structural hits',
  P3: 'ML-only evidence never sets a role alone',
  P4: 'Primary-metabolism filter (fixed)',
  P5: 'Starship machinery precedence',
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
  P17: 'EC numbers need independent agreement',
  P18: 'Predicted product names: a ranked ladder, ENZYME names first',
  P19: 'The virulence axis: a property beside the role, and the role virulence when it is supported',
  P20: 'The fallback roles: a gene with no role vote takes regulation, signaling, other enzymatic or other cellular',
};

/** The method families of the EC consensus (P17, T474), as `resources/annotation_policies.yaml` labels them (`P17.families.<id>.label`). */
export const EC_FAMILY_WORDS: Readonly<Record<string, string>> = {
  ORTH: 'orthology',
  REF: 'characterised reference',
  ML: 'learned predictor',
  FAM: 'specialised family classifier',
};

/** A family's words, or the id as recorded for one this build does not know. */
export const ecFamilyWord = (family: string): string => EC_FAMILY_WORDS[family] ?? family;

/** A protein class's words: `label` of each class of `resources/annotation_class_map.yaml` (`protein_class` is its `id`). */
export const CLASS_LABELS: Readonly<Record<string, string>> = {
  starship_captain: 'candidate Starship captain (tyrosine recombinase)',
  starship_family_component: 'Starship component (starfish gene family)',
  fatty_acid_synthase: 'fungal type I fatty acid synthase subunit',
  polyketide_synthase: 'type I polyketide synthase',
  type_iii_polyketide_synthase: 'type III polyketide synthase',
  nonribosomal_peptide_synthetase: 'nonribosomal peptide synthetase',
  nrps_like: 'NRPS-like enzyme (adenylation and thiolation domains)',
  terpene_cyclase: 'terpene cyclase',
  dmats_prenyltransferase: 'dimethylallyl tryptophan synthase-type prenyltransferase',
  isocyanide_synthase: 'isocyanide synthase',
  domesticated_transposase: 'transposable-element-derived protein of a domesticated-transposase family (CENP-B-like)',
  transposable_element: 'transposable-element-derived protein (transposase, integrase or reverse transcriptase)',
  spore_killer: 'spore-killer (SPOK) protein',
  arsenic_resistance_enzyme: 'arsenic-resistance enzyme (ArsH, arsenate reductase or arsenite methyltransferase)',
  arsenite_efflux_transporter: 'arsenite efflux transporter (ACR3 family)',
  heavy_metal_atpase: 'heavy-metal P1B-type ATPase (heavy-metal-associated domain)',
  chromate_transporter: 'chromate transporter',
  formaldehyde_detoxification_enzyme: 'formaldehyde-detoxification enzyme (glutathione-dependent formaldehyde dehydrogenase or S-formylglutathione hydrolase)',
  formaldehyde_activating_enzyme: 'glutathione-dependent formaldehyde-activating enzyme (S-(hydroxymethyl)glutathione synthase)',
  metallothionein: 'metallothionein (metal-binding, metal-thiolate cluster)',
  phytochelatin_synthase: 'phytochelatin synthase (glutathione gamma-glutamylcysteinyltransferase)',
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
  nlr_like: 'NLR-like protein (NACHT or NB-ARC domain)',
  het_domain: 'heterokaryon-incompatibility (HET) domain protein',
  helo_domain: 'HeLo or prion-forming-domain protein (heterokaryon incompatibility)',
  protein_kinase: 'protein kinase (serine/threonine, tyrosine or histidine kinase)',
  histone_modifying_protein: 'histone-modifying protein (JmjC or SET domain)',
  chromatin_reader: 'chromatin-reading protein (chromodomain, bromodomain or BAH domain)',
  dna_repair_replication_protein: 'DNA repair or replication protein',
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
  bcs1_mitochondrial_chaperone: 'BCS1-like mitochondrial chaperone (AAA ATPase)',
  aph_like_phosphotransferase: 'aminoglycoside phosphotransferase-like phosphotransferase (protein-kinase-like fold, substrate not predicted)',
  otu_deubiquitinase: 'OTU deubiquitinase (A20, Cezanne and Trabid family)',
  dynamin_like_gtpase: 'dynamin-like GTPase (dynamin, GTPase, stalk or GTPase effector domain)',
  cyclin: 'cyclin (PHO80-like family or cyclin N-terminal domain)',
  hsp70_chaperone: 'Hsp70 chaperone (heat shock protein 70 family)',
  dnaj_co_chaperone: 'DnaJ co-chaperone (J-domain protein)',
  phosphoribosyltransferase: 'phosphoribosyltransferase (type I PRT domain)',
  endosulfine: 'endosulfine family protein (Igo1 and Igo2-like regulatory phosphoprotein)',
  tcdb_transport_system: 'transport system (TCDB family)',
  tcdb_putative_transport_system: 'putative transport system',
  tcdb_accessory_factor: 'accessory factor of a transport system (TCDB class 8)',
  ankyrin_repeat_protein: 'ankyrin repeat protein',
  f_box_protein: 'F-box protein',
  btb_poz_protein: 'BTB/POZ domain protein',
  leucine_rich_repeat_protein: 'leucine-rich repeat protein',
  tpr_repeat_protein: 'tetratricopeptide repeat (TPR) protein',
  wd40_repeat_protein: 'WD40-repeat protein',
  kelch_repeat_protein: 'kelch-repeat protein',
  ring_finger_protein: 'RING-type zinc-finger protein',
  kinase_like_fold_protein: 'protein-kinase-like fold protein (not called a kinase)',
  pth11_like_rhodopsin_protein: 'PTH11-like fungal rhodopsin-domain protein',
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

/** The gene evidence rows are on their way from the server (T352). */
export const GENE_EVIDENCE_LOADING = "Loading the evidence rows behind this cluster's gene summaries from the server.";

/** What the page says before the server's own words when it did not give the gene evidence rows (T352). */
export const GENE_EVIDENCE_FAILED = "The server did not give the evidence rows of this cluster's genes:";

/** A dataset opened from a file has no sample on the server to ask: the rows are in the sample's results (T352). */
export const GENE_EVIDENCE_NOT_SERVED = `This dataset was opened from a file, so there is no sample on the server to ask for the evidence rows of this cluster's genes: they are in bgc_annotate/evidence/<annotator>.tsv of the sample's results, one row per feature, under the evidence ids listed here.`;

/** Evidence ids the summary lists and the tables hold no row of the gene for (T352): never a row made up for them. */
export const GENE_EVIDENCE_NOT_FOUND = `The summary lists these evidence ids and the sample's evidence tables (bgc_annotate/evidence/<annotator>.tsv) hold no row of this gene under them: the tables and the report come from different runs, or a table was removed. Re-run ${STEP} on this sample.`;

/** The BGC-level rows are on their way from the server (T350). */
export const CONTEXT_ROWS_LOADING = "Loading this cluster's BGC-level evidence rows from the server.";

/** What the page says before the server's own words when it did not give the BGC-level rows (T350). */
export const CONTEXT_ROWS_FAILED = "The server did not give this cluster's BGC-level evidence rows:";

/** A dataset opened from a file has no sample on the server to ask: the rows are in the sample's results (T350). */
export const CONTEXT_ROWS_NOT_SERVED = `This dataset was opened from a file, so there is no sample on the server to ask for this cluster's BGC-level evidence rows: they are in bgc_annotate/evidence/<annotator>.bgc.tsv of the sample's results.`;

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
const isIntegrityKind = (value: unknown): value is IntegrityKind => typeof value === 'string' && (INTEGRITY_KINDS as readonly string[]).includes(value);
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

/**
 * The two roles that may stand at E5 because the track gives them, not an evidence level (`ROLES_WITHOUT_A_LEVEL` of `consolidation/models.py`, T826: the rows of the virulence axis and of the self-resistance track
 * inform no level), each with the words that say where the role comes from (T827, the user's decision of 2026-11-21: wording only, no rule changed). E5's own name, "Nothing informative", would say the gene has no
 * evidence, which for these two roles is not what E5 means.
 */
export const ROLE_WITHOUT_A_LEVEL_WORDS: Readonly<Record<string, string>> = {
  virulence: 'Level not informed: the role comes from the virulence track',
  resistance_immunity: 'Level not informed: the role comes from the self-resistance track',
};

/** The name of a level beside a gene's role: E5 beside `virulence` or `resistance_immunity` is "Level not informed: ...", every other pair is the level's own name; an unknown level is `null`. */
export const levelNameFor = (level: string, role: string | null): string | null => {
  if (!isLevel(level)) return null;
  if (level === 'E5' && role !== null && Object.prototype.hasOwnProperty.call(ROLE_WITHOUT_A_LEVEL_WORDS, role)) return ROLE_WITHOUT_A_LEVEL_WORDS[role];
  return LEVEL_NAMES[level];
};

/** An integrity value as written, its underscores read as spaces (`truncated_model` is "truncated model"). */
export const integrityWord = (value: string): string => value.split('_').join(' ');

/** The title of an integrity verdict: its kind's label, or the feature's name when the record names none (T820). */
export const integrityTitle = (kind: IntegrityKind | null): string => (kind === null ? INTEGRITY_CHECK_TITLE : INTEGRITY_KIND_LABELS[kind]);

/** A gene's verdict as the cell of a gene table says it (T820): "Catalytic integrity: competent", "Domain integrity: degraded"; a record that names no kind keeps "Integrity: competent". */
export const integrityLine = (value: { kind: IntegrityKind | null; title: string; word: string; source?: IntegrityVerdictSource | null }): string =>
  `${value.kind === null ? 'Integrity' : value.title}: ${value.word}${value.source === 'pirsr' ? ' (PIRSR)' : ''}`;

/** A protein class by its label in the class map; an id the map does not hold is printed as recorded. */
export const classWord = (id: string): string => CLASS_LABELS[id] ?? id;

/** The class of a gene starfish's YR search called (`protein_class`, the class map's `starship_captain`), and its label on a Starship sequence (`label_step_0` of the class map, T634). */
export const STARSHIP_CAPTAIN_CLASS = 'starship_captain';
export const STARSHIP_CAPTAIN_STEP_0_LABEL = 'Starship captain (tyrosine recombinase)';

/**
 * A protein class's words in the dataset's own (T634, board decision 74): on a Starship sequence (`captain.starship`, from `utils/captainOrientation.ts` `captainWords`, asked by the
 * caller) a starfish YR call is a captain and the class reads as the class map's `label_step_0`, `Starship captain (tyrosine recombinase)`; on a whole genome it is the candidate
 * (`CLASS_LABELS`, the class map's `label`). Every other class is `classWord`'s: the one decision is Python's `captain_words.py`, which words BGC Annotate's own sentences.
 */
export const classWordFor = (id: string, captain: CaptainWords): string =>
  id === STARSHIP_CAPTAIN_CLASS && captain.starship ? STARSHIP_CAPTAIN_STEP_0_LABEL : classWord(id);

/** `P13: Membership support`; a policy the spec does not list as recorded. */
export const policyWord = (policy: string): string => (POLICY_TITLES[policy] ? `${policy}: ${POLICY_TITLES[policy]}` : policy);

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
  /** The row's qualifiers (a JSON object) as recorded, in the order recorded; `[]` when the row has none. */
  qualifiers: QualifierView[];
}

/** One qualifier of a row: its key and its value as text (a string as it is, anything else as compact JSON). */
export interface QualifierView {
  key: string;
  value: string;
}

/** The rows of one annotator and feature type, in the order the report keeps them. */
export interface EvidenceRowGroup {
  annotator: string;
  featureType: string;
  rows: EvidenceRowView[];
}

/**
 * A BGC's BGC-level rows as the page can show them now: on their way (`loading`), refused or unreadable (`error`: the server's
 * words), not askable (`not_served`: a dataset opened from a file, with no rows inline), recorded as none, or the rows.
 */
export type ContextRowsView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'none'; note: string }
  | { state: 'rows'; total: number; groups: EvidenceRowGroup[] };

export const CONTEXT_ROWS_LOADING_VIEW: ContextRowsView = { state: 'loading', note: CONTEXT_ROWS_LOADING };
export const CONTEXT_ROWS_NOT_SERVED_VIEW: ContextRowsView = { state: 'not_served', note: CONTEXT_ROWS_NOT_SERVED };

/** The server's refusal, or the reason a request failed, in the page's words and the server's own. */
export function contextRowsFailed(reason: string): ContextRowsView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? CONTEXT_ROWS_FAILED.replace(/:$/, '.') : `${CONTEXT_ROWS_FAILED} ${why}` };
}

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
    qualifiers: Object.entries(qualifiers).map(([key, value]) => ({ key, value: typeof value === 'string' ? value : JSON.stringify(value) })),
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
  /** Competent over assessed genes of either kind; `not_run` when the integrity annotator did not run, `none_assessed` when no gene was. */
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
  /** The BGC-level rows the dataset itself carries (a dataset written before T350), or null: the page asks the server. */
  inlineContextRows: ContextRowsView | null;
  /** BGC Annotate's MIBiG analogue of the cluster (T524): `mibigAnalogue()`'s view of this same summary. */
  mibigAnalogue: MibigAnalogueView;
  /** BGC Annotate's curated match of the cluster (T600): `curatedMatch()`'s view of this same summary. */
  curatedMatch: CuratedMatchView;
  /** Where the cluster lies in its Starship element (T686's `starship_cargo`, T685's row): a position and nothing else; `not_recorded` draws nothing, never "not cargo". */
  starshipCargo: StarshipCargoView;
  /** The cluster's resistance-candidate block (T694's `resistance_candidates`, policy P6): a statement about the cluster that sets no role; `not_recorded` draws nothing, never "no candidate". */
  resistanceBlock: ResistanceBlockView;
  /** What LOCALIZER found among the cluster's genes (T831's `host_localization`): where its secreted proteins would go inside a PLANT cell; `not_recorded` draws nothing, never "nothing is targeted". */
  hostLocalization: BgcHostLocalizationView;
}

export type BgcAnnotationView =
  | { state: 'not_in_dataset'; note: string }
  | { state: 'no_annotator'; note: string; bgcId: string; genes: number; method: string }
  | { state: 'annotated'; summary: BgcSummaryView };

/** The rows of an object of evidence rows by evidence id: the rows, or none. */
function rowsView(raw: Record<string, unknown>): ContextRowsView {
  const rows = Object.values(raw)
    .map((row) => rowView(row as AnnotationEvidence))
    .filter((row): row is EvidenceRowView => row !== null);
  if (rows.length === 0) return { state: 'none', note: CONTEXT_ROWS_NONE };
  return { state: 'rows', total: rows.length, groups: groupRows(rows) };
}

/**
 * The BGC-level rows a dataset itself carries on a BGC's summary, or `null` when it carries none (T350: the dataset the server
 * serves never does, so the page asks for them; a dataset written before T350 and opened from a file may, and then they are
 * read as they stand). `{}` is a record of none, which is not the rows being absent.
 */
export function inlineContextRows(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): ContextRowsView | null {
  const summary: unknown = bgc?.annotation;
  if (!isObject(summary) || !('context_rows' in summary)) return null;
  const raw = summary.context_rows;
  return isObject(raw) ? rowsView(raw) : null;
}

/**
 * The server's answer to `GET /api/results/annotation-context` for `bgcId` as the page shows it: the rows, or none. An answer
 * that is not that body, or is for another BGC, is an error and never rows (the page does not guess what it was sent).
 */
export function contextRowsFromResponse(payload: unknown, bgcId: string): ContextRowsView {
  if (!isObject(payload) || !isObject(payload.context_rows)) return contextRowsFailed('its answer holds no object of evidence rows.');
  if (payload.bgc_id !== bgcId) return contextRowsFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);
  return rowsView(payload.context_rows);
}

/**
 * The gene evidence rows of a BGC's genes as the page can show them now (T352): on their way (`loading`), refused or unreadable
 * (`error`: the server's words), not askable (`not_served`: a dataset opened from a file), or the rows, by gene (locus tag) and by
 * evidence id. A gene with no entry has no row; which ids of a gene have none is `geneEvidenceOf`'s answer.
 */
export type GeneEvidenceRowsView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'rows'; byGene: ReadonlyMap<string, ReadonlyMap<string, EvidenceRowView>> };

export const GENE_EVIDENCE_LOADING_VIEW: GeneEvidenceRowsView = { state: 'loading', note: GENE_EVIDENCE_LOADING };
export const GENE_EVIDENCE_NOT_SERVED_VIEW: GeneEvidenceRowsView = { state: 'not_served', note: GENE_EVIDENCE_NOT_SERVED };

/** The server's refusal, or the reason a request failed, in the page's words and the server's own. */
export function geneEvidenceFailed(reason: string): GeneEvidenceRowsView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? GENE_EVIDENCE_FAILED.replace(/:$/, '.') : `${GENE_EVIDENCE_FAILED} ${why}` };
}

/**
 * The server's answer to `GET /api/results/annotation-evidence` for `bgcId` as the page shows it. An answer that is not that body, or
 * is for another BGC, is an error and never rows. A row is shown for the gene it is the row of and under its own evidence id: a row
 * that names another gene, or another id than its key, or that has no id or annotator, is dropped (its id is then one the tables
 * hold no row for), so no gene is shown another gene's row.
 */
export function geneEvidenceFromResponse(payload: unknown, bgcId: string): GeneEvidenceRowsView {
  if (!isObject(payload) || !isObject(payload.gene_rows)) return geneEvidenceFailed('its answer holds no object of gene evidence rows.');
  if (payload.bgc_id !== bgcId) return geneEvidenceFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);
  const byGene = new Map<string, ReadonlyMap<string, EvidenceRowView>>();
  for (const [locusTag, rows] of Object.entries(payload.gene_rows)) {
    if (!isObject(rows)) return geneEvidenceFailed(`its answer holds no object of rows for gene ${locusTag}.`);
    const held = new Map<string, EvidenceRowView>();
    for (const [evidenceId, raw] of Object.entries(rows)) {
      const row = isObject(raw) && raw.locus_tag === locusTag && raw.evidence_id === evidenceId ? rowView(raw as unknown as AnnotationEvidence) : null;
      if (row !== null) held.set(evidenceId, row);
    }
    if (held.size > 0) byGene.set(locusTag, held);
  }
  return { state: 'rows', byGene };
}

/** What the drawer of one gene shows of its evidence rows. */
export type GeneEvidenceView =
  | { state: 'loading' | 'error' | 'not_served'; note: string }
  | { state: 'rows'; shown: EvidenceRowView[]; notFound: string[] };

/**
 * A gene's evidence ids resolved against the rows the server gave: the rows in the order of the ids, and the ids the answer holds no
 * row of this gene for (`notFound`). While the answer is not rows, it is the view's own note (the ids are still listed by the drawer).
 */
export function geneEvidenceOf(view: GeneEvidenceRowsView, locusTag: string, ids: readonly string[]): GeneEvidenceView {
  if (view.state !== 'rows') return { state: view.state, note: view.note };
  const held = view.byGene.get(locusTag);
  const shown: EvidenceRowView[] = [];
  const notFound: string[] = [];
  for (const id of ids) {
    const row = held?.get(id);
    if (row) shown.push(row);
    else notFound.push(id);
  }
  return { state: 'rows', shown, notFound };
}

const familyList = (values: unknown, annotator: string, run: readonly string[]): AnnotatorListView => {
  if (!run.includes(annotator)) return { state: 'not_run', annotator };
  const list = strings(values);
  return list.length === 0 ? { state: 'none' } : { state: 'values', values: list };
};

// ---------------------------------------------------------------------------------------------------------------------
// The MIBiG analogue (T480, read since T524)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The sources BGC Annotate's analogue chooses among (`MIBIG_ANALOGUE_SOURCES` of `models.py`): KnownClusterBlast, the fungal entries of MIBiG 5.0rc1 and, since
 * T598, the entries of FunBGCs. The field keeps the name `mibig_analogue`; a source other than MIBiG says so in its words and its release.
 */
export const MIBIG_ANALOGUE_SOURCES = ['knownclusterblast', 'reference_homology', 'funbgcs_entry'] as const;
export type MibigAnalogueSource = (typeof MIBIG_ANALOGUE_SOURCES)[number];

/**
 * What names each source: long (the sentence), short (the table cell's) and plain (in a list of the sources that ran). KnownClusterBlast is antiSMASH's (or FunSuite's search with the
 * same algorithm); since T536 its reference set is MIBiG 5.0rc1 where `funsuite setup --tools kcb_mibig5` ran and MIBiG 4.0 where it did not,
 * and the release is always the hit's own, never this word's. `reference_homology` is BGC Annotate's DIAMOND search of the BGC's proteins
 * against the fungal entries of MIBiG 5.0rc1 (T480). `funbgcs_entry` (T598) is the same search's hits to the entries of FunBGCs, a collection of its own (a
 * pinned snapshot with no numbered release), grouped one-to-one over each entry's genes: it is never worded as MIBiG or as KnownClusterBlast. A source the helper
 * does not know (a newer vocabulary) is printed as recorded.
 */
export const MIBIG_ANALOGUE_SOURCE_WORDS: Readonly<Record<MibigAnalogueSource, { long: string; short: string; plain: string }>> = {
  knownclusterblast: { long: 'KnownClusterBlast', short: 'KnownClusterBlast', plain: 'KnownClusterBlast' },
  reference_homology: {
    long: "BGC Annotate's similarity to the fungal MIBiG entries (reference_homology)",
    short: 'Fungal MIBiG entries (reference_homology)',
    plain: 'the fungal MIBiG entries',
  },
  funbgcs_entry: {
    long: "BGC Annotate's similarity to the FunBGCs entries (reference_homology)",
    short: 'FunBGCs entries (reference_homology)',
    plain: 'the FunBGCs entries',
  },
};

/** The MIBiG release in words: `MIBiG 5.0rc1 (pre-release)`. The release a source records carries its own `(pre-release)`; one that says it is a pre-release in `release_status` only gets it added. */
export function mibigReleaseWords(release: string | null, releaseStatus: string | null): string {
  if (release === null) return 'MIBiG (release not recorded)';
  return releaseStatus === 'pre-release' && !/pre-release/i.test(release) ? `MIBiG ${release} (pre-release)` : `MIBiG ${release}`;
}

/**
 * The release of an analogue's reference in words, by the source that says it: a MIBiG source is `MIBiG 5.0rc1 (pre-release)` (`mibigReleaseWords`), FunBGCs is `FunBGCs 2026-10-02+654b43f`
 * (its pinned snapshot; never "MIBiG"). A release the record does not give is said so.
 */
export function analogueReleaseWords(source: string | null, release: string | null, releaseStatus: string | null): string {
  if (source !== 'funbgcs_entry') return mibigReleaseWords(release, releaseStatus);
  if (release === null) return 'FunBGCs (release not recorded)';
  return releaseStatus === 'pre-release' && !/pre-release/i.test(release) ? `FunBGCs ${release} (pre-release)` : `FunBGCs ${release}`;
}

/** One reference of the analogue (`MibigAnalogueHit` of `models.py`) in words; every value is the record's, nothing is computed. */
export interface MibigAnalogueHitView {
  accession: string;
  name: string | null;
  source: string;
  sourceLong: string;
  sourceShort: string;
  /** `MIBiG 5.0rc1 (pre-release)`, or `FunBGCs 2026-10-02+654b43f` for a FunBGCs entry. */
  releaseWords: string;
  preRelease: boolean;
  /** The share of the reference's genes a one-to-one matching pairs, a whole percent; null when the record gives none. */
  oneToOne: number | null;
  referenceGenes: number | null;
  matchedGenes: number | null;
  /** The hit sits exactly on the one-to-one floor (`label_eligible` `"borderline"`): it passes the rule. */
  onFloor: boolean;
  /** The entry is of the same strain or species as the genome (T437 `non_independent`); null: not assessed or not recorded. */
  sameStrainOrSpecies: boolean | null;
  /** One sentence: the reference, its similarity, its source and release. */
  words: string;
}

/** What a BGC's summary says of its MIBiG analogue, or why it says nothing (never "no analogue" for "not assessed"). */
export type MibigAnalogueView =
  | { state: 'not_recorded'; note: string }
  | { state: 'not_assessed'; note: string }
  | { state: 'none_eligible'; note: string; judged: number; belowFloor: number | null }
  | { state: 'chosen'; analogue: MibigAnalogueHitView; alternatives: MibigAnalogueHitView[]; note: string };

export const MIBIG_ANALOGUE_NOT_RECORDED =
  "This cluster's summary records no MIBiG analogue (it was written before BGC Annotate recorded one): nothing is said of it.";
export const MIBIG_ANALOGUE_NOT_ASSESSED =
  'BGC Annotate assessed no MIBiG analogue for this cluster: neither KnownClusterBlast nor the similarity to the fungal MIBiG entries ran in its run.';
/** The same, for a summary that names FunBGCs among its sources (T598): none of the three ran. */
export const MIBIG_ANALOGUE_NOT_ASSESSED_WITH_FUNBGCS =
  'BGC Annotate assessed no curated analogue for this cluster: none of KnownClusterBlast, the similarity to the fungal MIBiG entries and the similarity to the FunBGCs entries ran in its run.';

const analogueSourceWords = (source: string) =>
  (MIBIG_ANALOGUE_SOURCES as readonly string[]).includes(source)
    ? MIBIG_ANALOGUE_SOURCE_WORDS[source as MibigAnalogueSource]
    : { long: source, short: source, plain: source };

function analogueHitView(raw: unknown): MibigAnalogueHitView | null {
  if (!isObject(raw)) return null;
  const accession = text(raw.accession);
  const source = text(raw.source);
  if (accession === null || source === null) return null;
  const name = text(raw.name);
  const release = text(raw.release);
  const status = text(raw.release_status);
  const releaseWords = analogueReleaseWords(source, release, status);
  const oneToOne = count(raw.similarity_one_to_one);
  const referenceGenes = count(raw.ref_genes_total);
  const matchedGenes = count(raw.ref_genes_matched);
  const { long, short } = analogueSourceWords(source);
  const what = name !== null ? `${name} (${accession})` : accession;
  const percent = oneToOne !== null ? ` (${oneToOne} %)` : '';
  const measure =
    matchedGenes !== null && referenceGenes !== null
      ? `${matchedGenes} of the reference's ${referenceGenes} genes matched one-to-one${percent}`
      : oneToOne !== null
        ? `${oneToOne} % of the reference's genes matched one-to-one`
        : 'no similarity recorded';
  return {
    accession,
    name,
    source,
    sourceLong: long,
    sourceShort: short,
    releaseWords,
    preRelease: status === 'pre-release' || /pre-release/i.test(release ?? ''),
    oneToOne,
    referenceGenes,
    matchedGenes,
    onFloor: raw.label_eligible === 'borderline',
    sameStrainOrSpecies: typeof raw.non_independent === 'boolean' ? raw.non_independent : null,
    words: `${what}: ${measure}; ${long}, ${releaseWords}.`,
  };
}

const sourcesThatRan = (raw: Record<string, unknown>): string[] =>
  MIBIG_ANALOGUE_SOURCES.filter((source) => isObject(raw.sources) && raw.sources[source] === true).map((source) => MIBIG_ANALOGUE_SOURCE_WORDS[source].plain);

/** A summary written since T598 names FunBGCs among its sources (the key is there, true or false); an older one has the two sources and says nothing of FunBGCs. */
const namesFunbgcs = (raw: Record<string, unknown>): boolean => isObject(raw.sources) && 'funbgcs_entry' in raw.sources;

const joinWords = (words: readonly string[]): string => (words.length <= 2 ? words.join(' and ') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);

/**
 * BGC Annotate's MIBiG analogue of a cluster (T480, read since T524: `ConsolidatedBGC.annotation.mibig_analogue`; data dictionary §8.E): the
 * ONE reader of that field. `null` when the dataset holds no BGC Annotate summary of the cluster, or one of a run with no annotator (no
 * annotation is not a finding: the cell then says what the consolidation says and nothing of BGC Annotate). Otherwise `chosen` (the
 * reference that may name the cluster, from KnownClusterBlast, from the fungal MIBiG 5.0rc1 entries or (since T598) from the entries of FunBGCs, with its source and release, and the other
 * references that qualify), `none_eligible` (a source ran and no reference may name the cluster), `not_assessed` (neither source ran) or
 * `not_recorded` (a summary written before the analogue). The analogue is similarity: never an identification, never a novelty claim.
 */
export function mibigAnalogue(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): MibigAnalogueView | null {
  const summary: unknown = bgc?.annotation;
  if (!isObject(summary) || strings(summary.tools_run).length === 0) return null;
  const raw = summary.mibig_analogue;
  if (!isObject(raw)) return { state: 'not_recorded', note: MIBIG_ANALOGUE_NOT_RECORDED };
  if (raw.status === 'not_assessed') return { state: 'not_assessed', note: namesFunbgcs(raw) ? MIBIG_ANALOGUE_NOT_ASSESSED_WITH_FUNBGCS : MIBIG_ANALOGUE_NOT_ASSESSED };
  if (raw.status === 'none_eligible') {
    const judged = Object.values(isObject(raw.judged) ? raw.judged : {}).reduce<number>((sum, n) => sum + (count(n) ?? 0), 0);
    const below = isObject(raw.judged_below_floor)
      ? Object.values(raw.judged_below_floor).reduce<number>((sum, n) => sum + (count(n) ?? 0), 0)
      : null;
    const ran = sourcesThatRan(raw);
    const belowWords =
      below !== null && below > 0 ? ` ${below} more ${below === 1 ? 'entry matched' : 'entries matched'} too few of the cluster's genes to be judged.` : '';
    // since T598 the references are MIBiG's and FunBGCs': the sentence says "curated references" for a summary that names FunBGCs among its sources, and keeps its words for an older one
    const kind = namesFunbgcs(raw) ? 'curated' : 'MIBiG';
    return {
      state: 'none_eligible',
      judged,
      belowFloor: below,
      note:
        `BGC Annotate judged ${judged} ${kind} ${judged === 1 ? 'reference' : 'references'}${ran.length > 0 ? ` from ${joinWords(ran)}` : ''} against this cluster's genes, ` +
        `and none may name it (reference size, matched core gene, query coverage, one-to-one similarity).${belowWords}`,
    };
  }
  const chosen = raw.status === 'chosen' ? analogueHitView(raw.analogue) : null;
  if (chosen === null) return { state: 'not_recorded', note: MIBIG_ANALOGUE_NOT_RECORDED };
  const alternatives = (Array.isArray(raw.alternatives) ? raw.alternatives : []).map(analogueHitView).filter((hit): hit is MibigAnalogueHitView => hit !== null);
  const also = alternatives.length > 0 ? ` ${alternatives.length} other ${alternatives.length === 1 ? 'reference' : 'references'} also qualify.` : '';
  const floor = chosen.onFloor ? ' Its one-to-one similarity sits exactly on the rule\'s floor.' : '';
  const strain = chosen.sameStrainOrSpecies === true ? ' The entry is of the same strain or species as this genome.' : '';
  return {
    state: 'chosen',
    analogue: chosen,
    alternatives,
    note: `BGC Annotate names ${chosen.words}${floor}${strain}${also} This is similarity of gene content, not an identification of the cluster.`,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The BGC's curated match, S1 to S4 (T600: `curated_match` and `curated_match_lookup` of the summary; data dictionary §8.E3 to §8.E11)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * What each label of a curated match says and may claim (`CURATED_MATCH_LABEL_NAMES` and the claims of `bgc_annotate/curated_match.py`; `annotationRecord.test.mjs` compares them with the module):
 * S1 `same_cluster`, S2 `orthologous_cluster`, S3 `related_partial`, S4 `weak`. A label is a claim about similarity to a curated reference, never an identification and never a novelty claim.
 */
export const CURATED_LABEL_WORDS: Readonly<Record<CuratedMatchLabel, { name: string; word: string; claim: string }>> = {
  S1: { name: 'same_cluster', word: 'Same cluster', claim: "the reference's compound set is this cluster's curated chemistry" },
  S2: { name: 'orthologous_cluster', word: 'Orthologous cluster', claim: "the reference's compound is a curated analogue (not claimed identical)" },
  S3: { name: 'related_partial', word: 'Related, partial', claim: "only the reference's name and class are given, as an analog" },
  S4: { name: 'weak', word: 'Weak', claim: 'nothing is propagated' },
};

/** The notes of a record that change no label (`CuratedMatchRecord.flags`), in the producer's order of meaning; a flag the helper does not know is printed as recorded. */
export const CURATED_FLAG_WORDS: Readonly<Record<string, string>> = {
  compound_name_disagreement: "the two databases name different compounds for this locus (a family name against a compound, as a rule)",
  supercluster_reference: 'a FunBGCs entry that holds more than one cluster and could not be cut along MIBiG entries here: judged on the part of it this cluster matches, at most S3',
  supercluster_part: "the FunBGCs side is a part of an entry that holds more than one cluster: the genes of the entry that pair with this MIBiG entry, judged as a reference of their own",
  non_independent: "the reference is of this genome's strain or species (it counts, and is flagged)",
  collinearity_low: 'the matched genes do not keep the gene order of the reference',
  collinearity_not_assessed: 'no gene order could be judged for the deciding entry (fewer than three positioned pairs, or the database has no positions)',
  taxon_not_assessed: "the entry's organism has no NCBI taxid in the pinned taxonomy, or the genome records no taxon: no S1 or S2 is possible",
  non_deciding_entry_listed: 'an entry of this locus is retired or pending in MIBiG: listed, never deciding',
  retired_entry_corroborates: 'a retired MIBiG entry names a compound of this locus: corroboration only',
  no_deciding_source: 'no entry of this locus is active in the curated table: nothing decides a label',
};

/** The checks a source may miss for a better label (`CuratedMatchSourceRecord.label_failed`); one the helper does not know is printed as recorded. */
export const CURATED_CHECK_WORDS: Readonly<Record<string, string>> = {
  taxon_relation: "the entry's organism is not of the genome's strain or species (S1) or genus (S2)",
  reference_coverage: 'too few of the reference genes are matched',
  mean_identity: 'the matched genes are less than 95 % identical on average',
  backbone_missing: 'a backbone gene of the reference is missing',
  tailoring_missing: 'a tailoring (or unknown-role) gene of the reference is missing',
  collinearity: 'the matched genes do not keep the gene order of the reference',
  backbone_identity: 'the backbone gene is too different',
  backbone_not_matched: 'no backbone gene is matched',
  reference_genes_below_minimum: 'the reference has fewer than three genes',
  reference_gene_list_incomplete: "the reference's gene list is not the entry's",
  backbone_identity_and_reference_coverage: 'neither the backbone identity nor the coverage reaches 50 %',
};

export const CURATED_MATCH_NOT_RECORDED =
  "This cluster's summary records no curated match (it was written before BGC Annotate decided one): nothing is said of it.";

/** One database's account of a match (`CuratedMatchSourceRecord`) in words; every value is the record's, nothing is computed. */
export interface CuratedSourceView {
  source: string;
  /** `MIBiG 5.0rc1 (pre-release)` or `FunBGCs 2026-10-02+654b43f`. */
  databaseWords: string;
  accession: string;
  entryLabel: string | null;
  label: string;
  labelWord: string;
  entryStatus: string;
  decides: boolean;
  notDecidingReason: string | null;
  taxonWords: string;
  /** The entry's organism and its taxon relation to the genome as the record names them (`same species`); null where the record has none. */
  organism: string | null;
  relationWords: string | null;
  /** The matched genes' mean identity (`98 %`) and whether a gene order was measured for this source (a Kendall tau), as the record has them. */
  meanIdentity: string | null;
  orderMeasured: boolean;
  /** The same numbers as recorded (T802: a dashboard's gauge): the mean identity of the paired genes, 0 to 1; the reference's genes and how many were matched; the absolute Kendall tau of the gene order and the pairs it was measured over. `null` where the record has none. */
  identity: number | null;
  /** The share of the reference's genes matched one to one (`reference_coverage`), 0 to 1; `null` where the record has none. */
  coverage: number | null;
  referenceGenes: number | null;
  referenceGenesMatched: number | null;
  orderTau: number | null;
  orderPairs: number | null;
  /** The matched reference genes of the genes judged, and the mean identity. */
  matchWords: string;
  backboneWords: string;
  /** The missing genes by role, `2 tailoring, 1 transport`, or null when none is missing. */
  missingWords: string | null;
  missing: { reference: string; name: string | null; role: string; searchable: boolean }[];
  orderWords: string;
  /** Why this source's own label is not a better one: the recorded checks, in words. */
  whyNotBetter: string[];
  supercluster: string | null;
  /**
   * What the supercluster fact is, in one word, for a FunBGCs entry that holds more than one cluster (rule BA-33): `part` (cut along one of its MIBiG entries and judged as a reference of its own),
   * `remainder` (the genes none of its MIBiG entries pair) or `capped` (not cut, at most S3); null for an entry that is no supercluster.
   */
  superclusterKind: 'part' | 'remainder' | 'capped' | null;
  /** The rule that gave this source's label (rule BA-32): `own_strain_near_identical` for an entry of the genome's own strain whose matched genes are near-identical, else `thresholds` (also a report written before the rule). */
  labelBasis: CuratedLabelBasisView;
  unpairedGenes: string[];
}

/** The three states of a supercluster source in a word or two (rule BA-33), by `CuratedSourceView.superclusterKind`. */
export const SUPERCLUSTER_KIND_WORDS: Readonly<Record<NonNullable<CuratedSourceView['superclusterKind']>, string>> = {
  part: 'part of a supercluster',
  remainder: 'remainder of a supercluster',
  capped: 'supercluster, not cut',
};

/** The own-strain rule's label basis in a word or two (rule BA-32). */
export const OWN_STRAIN_BASIS_WORDS = 'Own strain, near-identical genes';

/** `thresholds` (S1 to S4 by the numbers) or `own_strain_near_identical` (rule BA-32). */
export type CuratedLabelBasisView = 'thresholds' | 'own_strain_near_identical';
const labelBasisOf = (raw: unknown): CuratedLabelBasisView => (raw === 'own_strain_near_identical' ? 'own_strain_near_identical' : 'thresholds');

export interface CuratedRecordView {
  recordId: string;
  mibig: string | null;
  funbgcs: string | null;
  label: CuratedMatchLabel;
  labelWord: string;
  labelName: string;
  /** `Both databases agree`, `MIBiG gives it`, `FunBGCs gives it`, or nothing decides. */
  labelSourceWords: string;
  claimWords: string;
  propagates: string[];
  sources: CuratedSourceView[];
  compounds: { key: string | null; name: string; inchikey: string | null; structureSource: string; sources: string[] }[];
  /** Which database gave the label (`both`: the two agree; `none`: no entry of the locus decides), as recorded. */
  labelSource: 'mibig' | 'funbgcs' | 'both' | 'none';
  flags: { id: string; words: string }[];
  /** The deciding entry is of the genome's strain or species (T437); null: not assessed. */
  sameStrainOrSpecies: boolean | null;
  /** The rule that gave the record's label (rule BA-32): the own-strain rule or the thresholds. */
  labelBasis: CuratedLabelBasisView;
  /** The source whose entry gave the label (FunBGCs only when it alone did; `both` is MIBiG's, listed first), its database and release in words, and its one-to-one coverage (0 to 1). */
  deciderSource: string | null;
  releaseWords: string;
  coverage: number | null;
  /** One sentence: the label, the entries, the claim. */
  words: string;
}

export type CuratedMatchView =
  | { state: 'not_recorded'; note: string }
  | { state: 'not_searched'; note: string; reason: string }
  | { state: 'no_record'; note: string; knownCluster: 'weak_similarity' | 'no_reference_match' | null; entriesBelowFloor: number }
  | {
      state: 'matched';
      label: CuratedMatchLabel;
      labelWord: string;
      knownCluster: 'curated_match' | 'weak_similarity' | 'no_reference_match' | null;
      best: CuratedRecordView;
      others: { recordId: string; label: CuratedMatchLabel; names: string[]; coverage: number | null }[];
      countsByLabel: { label: CuratedMatchLabel; count: number }[];
      weakNotListed: number;
      ruleVersion: string;
      note: string;
    };

const percent = (value: number | null): string | null => (value === null ? null : `${Math.round(value * 100)} %`);
const CURATED_LABELS: readonly CuratedMatchLabel[] = ['S1', 'S2', 'S3', 'S4'];
const isCuratedLabel = (value: unknown): value is CuratedMatchLabel => typeof value === 'string' && (CURATED_LABELS as readonly string[]).includes(value);

function databaseWords(source: string, release: string | null): string {
  const name = source === 'funbgcs' ? 'FunBGCs' : source === 'mibig' ? 'MIBiG' : source;
  return release === null ? `${name} (release not recorded)` : `${name} ${release}`;
}

function curatedSourceView(raw: unknown): CuratedSourceView | null {
  if (!isObject(raw)) return null;
  const source = text(raw.source);
  const accession = text(raw.accession);
  const label = raw.label;
  if (source === null || accession === null || !isCuratedLabel(label)) return null;
  const taxon = isObject(raw.taxon) ? raw.taxon : {};
  const relation = text(taxon.relation_name) ?? text(taxon.relation) ?? 'not recorded';
  const taxonName = text(taxon.name);
  const taxonWords = `${taxonName !== null ? `${taxonName}: ` : ''}${relation.replace(/_/g, ' ')}${text(taxon.basis) !== null ? ` (${String(taxon.basis).replace(/_/g, ' ')})` : ''}`;
  const total = count(raw.reference_genes);
  const matched = count(raw.reference_genes_matched);
  const identity = count(raw.mean_identity);
  const coverage = count(raw.reference_coverage);
  const matchWords =
    matched !== null && total !== null
      ? `${matched} of ${total} reference genes matched one-to-one${percent(coverage) !== null ? ` (${percent(coverage)})` : ''}${identity !== null ? `, mean identity ${percent(identity)}` : ''}`
      : 'no match numbers recorded';
  const backbone = isObject(raw.backbone) ? raw.backbone : {};
  const basis = text(backbone.basis);
  const bbMatched = count(backbone.matched);
  const bbGenes = count(backbone.reference_genes);
  const bbMissing = count(backbone.missing);
  const bbIdentity = count(backbone.identity_min);
  const backboneWords =
    basis === null
      ? 'backbone not recorded'
      : basis === 'none'
        ? 'no backbone gene is matched'
        : `${basis === 'reference_role' ? `${bbMatched ?? 0} of the reference's ${bbGenes ?? 0} backbone genes matched` : `a gene the BGC Mining tools call core is matched (the reference records no backbone gene)`}${bbMissing !== null && bbMissing > 0 ? `, ${bbMissing} missing` : ''}${bbIdentity !== null ? `, identity ${percent(bbIdentity)} at the lowest` : ''}`;
  const missing = (Array.isArray(raw.missing_genes) ? raw.missing_genes : [])
    .filter(isObject)
    .map((gene) => ({ reference: text(gene.reference) ?? '', name: text(gene.name), role: text(gene.role) ?? 'unknown', searchable: gene.searchable !== false }));
  const byRole = isObject(raw.missing_by_role) ? Object.entries(raw.missing_by_role).filter(([, n]) => (count(n) ?? 0) > 0) : [];
  const collinearity = isObject(raw.collinearity) ? raw.collinearity : null;
  const tau = collinearity === null ? null : count(collinearity.kendall_tau_abs);
  const orderWords =
    collinearity === null
      ? 'no gene order available for this source'
      : tau === null
        ? `no gene order judged${text(collinearity.reason) !== null ? ` (${text(collinearity.reason)})` : ''}`
        : `gene order kept: |Kendall tau| ${tau.toFixed(2)}${count(collinearity.collinear_blocks) !== null ? ` in ${count(collinearity.collinear_blocks)} block${count(collinearity.collinear_blocks) === 1 ? '' : 's'}` : ''}`;
  const failed = isObject(raw.label_failed) ? raw.label_failed : {};
  const next = label === 'S4' ? 'S3' : CURATED_LABELS[CURATED_LABELS.indexOf(label) - 1];
  const checks = label === 'S1' ? [] : strings(failed[next] ?? []);
  const supercluster = isObject(raw.supercluster) ? raw.supercluster : null;
  const status = text(raw.entry_status) ?? 'not_in_table';
  return {
    source,
    databaseWords: databaseWords(source, text(raw.release)),
    accession,
    entryLabel: text(raw.entry_label),
    label,
    labelWord: CURATED_LABEL_WORDS[label].word,
    entryStatus: status,
    decides: raw.decides === true,
    notDecidingReason: text(raw.not_deciding_reason),
    taxonWords,
    organism: taxonName,
    relationWords: text(taxon.relation_name) !== null || text(taxon.relation) !== null ? relation.replace(/_/g, ' ') : null,
    meanIdentity: percent(identity),
    orderMeasured: tau !== null,
    identity,
    coverage,
    referenceGenes: total,
    referenceGenesMatched: matched,
    orderTau: tau,
    orderPairs: collinearity === null ? null : count(collinearity.pairs),
    matchWords,
    backboneWords,
    missingWords: byRole.length === 0 ? null : byRole.map(([role, n]) => `${n} ${role}`).join(', '),
    missing,
    orderWords,
    whyNotBetter: checks.map((check) => CURATED_CHECK_WORDS[check] ?? check),
    supercluster: superclusterWords(supercluster, accession),
    superclusterKind: superclusterKindOf(supercluster),
    labelBasis: labelBasisOf(raw.label_basis),
    unpairedGenes: strings(raw.query_genes_unpaired),
  };
}

/**
 * The sentence for a supercluster FunBGCs entry (`CuratedMatchSourceRecord.supercluster`, T750): a part is cut along one of its MIBiG entries and judged as a reference of its own; a remainder or an
 * entry that could not be cut is capped, and the producer's reason (`split.reason`) says why. A record written before T750 has no `split` and keeps the words it had.
 */
function superclusterWords(supercluster: Record<string, unknown> | null, accession: string): string | null {
  if (supercluster === null) return null;
  const split = isObject(supercluster.split) ? supercluster.split : null;
  const state = split === null ? null : text(split.state);
  const entries = strings(supercluster.mibig_entries).join(' and ');
  if (state === 'part') {
    return `a part of a supercluster: the genes of ${accession} that pair with ${text(split?.mibig_entry) ?? 'one of its MIBiG entries'} (the crosswalk puts the entry at the locus of ${entries}); judged as a reference of its own, with no cap`;
  }
  const capped = 'judged on the genes this cluster matches, at most S3';
  const why = split === null ? null : text(split.reason);
  if (state === 'remainder') return `a supercluster: ${why ?? 'genes of the entry that none of its MIBiG entries pair'}; ${capped}`;
  const lead = text(supercluster.reason) === 'crosswalk_overlaps_several_mibig_entries' ? `a supercluster: the crosswalk puts it at the locus of ${entries}` : 'a supercluster: its name joins several compounds';
  return why === null ? `${lead}; ${capped}` : `${lead}; ${capped} (${why})`;
}

/** `part`, `remainder` or `capped` for a supercluster source (rule BA-33), as the producer's `split.state` says; null for a source that is none. A record written before the cut has no `split` and is `capped`. */
function superclusterKindOf(supercluster: Record<string, unknown> | null): CuratedSourceView['superclusterKind'] {
  if (supercluster === null) return null;
  const state = isObject(supercluster.split) ? text(supercluster.split.state) : null;
  return state === 'part' ? 'part' : state === 'remainder' ? 'remainder' : 'capped';
}

function curatedRecordView(raw: unknown): CuratedRecordView | null {
  if (!isObject(raw)) return null;
  const label = raw.label;
  const recordId = text(raw.record_id);
  if (!isCuratedLabel(label) || recordId === null) return null;
  const sources = (Array.isArray(raw.source_records) ? raw.source_records : []).map(curatedSourceView).filter((v): v is CuratedSourceView => v !== null);
  const sourceLabel = text(raw.label_source);
  const labelSourceWords =
    sourceLabel === 'both'
      ? 'both databases give it'
      : sourceLabel === 'mibig'
        ? 'MIBiG gives it'
        : sourceLabel === 'funbgcs'
          ? 'FunBGCs gives it'
          : 'no entry of this locus decides (retired or pending entries never decide)';
  const compounds = (Array.isArray(raw.compounds) ? raw.compounds : [])
    .filter(isObject)
    .map((c) => ({ key: text(c.key), name: text(c.name) ?? '', inchikey: text(c.inchikey), structureSource: text(c.structure_source) ?? 'none', sources: strings(c.sources) }));
  const flags = strings(raw.flags).map((id) => ({ id, words: CURATED_FLAG_WORDS[id] ?? id }));
  const mibig = text(raw.mibig);
  const funbgcs = text(raw.funbgcs);
  const entries = [mibig, funbgcs].filter((v): v is string => v !== null).join(' and ');
  const claim = CURATED_LABEL_WORDS[label].claim;
  const decider = (sourceLabel === 'funbgcs' ? sources.find((v) => v.source === 'funbgcs') : sources.find((v) => v.decides)) ?? null;
  const deciderRaw = (Array.isArray(raw.source_records) ? raw.source_records : []).find((r) => isObject(r) && decider !== null && r.accession === decider.accession);
  return {
    deciderSource: decider?.source ?? null,
    releaseWords: decider?.databaseWords ?? 'release not recorded',
    coverage: isObject(deciderRaw) ? count(deciderRaw.reference_coverage) : null,
    recordId,
    mibig,
    funbgcs,
    label,
    labelWord: CURATED_LABEL_WORDS[label].word,
    labelName: CURATED_LABEL_WORDS[label].name,
    labelSourceWords,
    labelSource: sourceLabel === 'both' || sourceLabel === 'mibig' || sourceLabel === 'funbgcs' ? sourceLabel : 'none',
    claimWords: claim,
    propagates: strings(raw.propagates),
    sources,
    compounds,
    flags,
    sameStrainOrSpecies: typeof raw.non_independent === 'boolean' ? raw.non_independent : null,
    labelBasis: labelBasisOf(raw.label_basis),
    words: `${label} ${CURATED_LABEL_WORDS[label].name.replace(/_/g, ' ')} to ${entries}: ${labelSourceWords}; ${claim}.`,
  };
}

/**
 * BGC Annotate's curated match of a cluster (T600: `ConsolidatedBGC.annotation.curated_match` and `curated_match_lookup`; data dictionary §8.E3 to §8.E11): the ONE reader of both fields.
 * `null` when the dataset holds no BGC Annotate summary of the cluster, or one of a run with no annotator. Otherwise `not_recorded` (a summary written before the card: nothing is said),
 * `not_searched` (the lookup did not happen: its recorded reason, never "no match"), `no_record` (searched, and no entry paired two of the cluster's genes) or `matched` (the best record
 * whole, the others in brief). The label is a claim about similarity to a curated reference, never an identification and never a novelty claim; `knownCluster` is the producer's, following the label.
 */
export function curatedMatch(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): CuratedMatchView | null {
  const summary: unknown = bgc?.annotation;
  if (!isObject(summary) || strings(summary.tools_run).length === 0) return null;
  const lookup = summary.curated_match_lookup;
  if (!isObject(lookup)) return { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED };
  if (lookup.state !== 'searched') {
    const reason = text(lookup.reason) ?? 'The record gives no reason.';
    return { state: 'not_searched', reason, note: `BGC Annotate did not look for curated matches for this cluster: ${reason}` };
  }
  const raw = summary.curated_match;
  const below = count(lookup.entries_below_floor) ?? 0;
  if (!isObject(raw)) return { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED };
  const known = raw.known_cluster === 'curated_match' || raw.known_cluster === 'weak_similarity' || raw.known_cluster === 'no_reference_match' ? raw.known_cluster : null;
  const label = raw.label;
  if (!isCuratedLabel(label)) {
    const belowWords = below > 0 ? ` ${below} ${below === 1 ? 'entry matched' : 'entries matched'} too few of the cluster's genes to be judged.` : '';
    return {
      state: 'no_record',
      knownCluster: known === 'curated_match' ? null : known,
      entriesBelowFloor: below,
      note: `BGC Annotate judged the entries of MIBiG and FunBGCs against this cluster's genes and none paired two of them.${belowWords} This is not a novelty claim.`,
    };
  }
  const best = curatedRecordView(raw.best);
  if (best === null) return { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED };
  const others = (Array.isArray(raw.others) ? raw.others : [])
    .filter(isObject)
    .map((o) => ({ recordId: text(o.record_id) ?? '', label: isCuratedLabel(o.label) ? o.label : ('S4' as CuratedMatchLabel), names: strings(o.names), coverage: count(o.reference_coverage) }));
  const byLabel = isObject(raw.records_by_label) ? raw.records_by_label : {};
  const weakNotListed = count(raw.weak_not_listed) ?? 0;
  return {
    state: 'matched',
    label,
    labelWord: CURATED_LABEL_WORDS[label].word,
    knownCluster: known,
    best,
    others,
    countsByLabel: CURATED_LABELS.map((l) => ({ label: l, count: count(byLabel[l]) ?? 0 })),
    weakNotListed,
    ruleVersion: text(raw.rule_version) ?? 'not recorded',
    note: `BGC Annotate's curated match of this cluster is ${best.words} This is similarity to a curated reference and a label of what it may claim, not an identification of the cluster.`,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The BGC's matches to the entries of FunBGCs (the `funbgcs_entry_similarity` rows of T598, their pairs and collinearity of T599)
// ---------------------------------------------------------------------------------------------------------------------

/** What the page says of the FunBGCs rows before the server has answered, when it refused, and when the dataset was opened from a file (the BGC-level rows are fetched, T350). */
export const FUNBGCS_ROWS_LOADING = "Loading this cluster's curated entries (FunBGCs and the fungal MIBiG entries) from the server.";
export const FUNBGCS_ROWS_FAILED = "The server did not give this cluster's curated entries (FunBGCs and the fungal MIBiG entries):";
export const FUNBGCS_ROWS_NOT_SERVED =
  "This dataset was opened from a file, so there is no sample on the server to ask for this cluster's curated entries: they are the funbgcs_entry_similarity and mibig_entry_similarity rows of bgc_annotate/evidence/reference_homology.bgc.tsv in the sample's results.";
/** The cluster has a summary and its BGC-level rows hold no FunBGCs entry. */
export const FUNBGCS_ROWS_NONE = `${STEP} recorded no match to an entry of FunBGCs for this cluster (an entry is a match only when at least two of the cluster's genes are matched to its genes one to one).`;
/** The words of what a FunBGCs match says of whether it may name the cluster (`label_eligible`; the rule is T479's, `KNOWN_CLUSTER_WORDS` of `knownCluster.ts` word the statuses). */
export const FUNBGCS_MATCH_ELIGIBILITY_WORDS = {
  true: 'Curated match: this entry may name the cluster',
  borderline: "Curated match, exactly at the rule's one-to-one floor: this entry may name the cluster",
  false: 'Weak similarity: this entry may not name the cluster (evidence only)',
  null: 'Not assessable under the rule: nothing is said of whether it may name the cluster',
} as const;

/** One gene of a FunBGCs entry that no pair reaches (`ref_genes_unmatched`): where the entry holds a second pathway, the genes of the other pathway are listed here. */
export interface FunbgcsUnmatchedGene {
  order: number | null;
  label: string;
  searchable: boolean | null;
}

/** One entry of FunBGCs a BGC matches, as the synteny tab draws it: every value is the row's own (T598), its pairs and collinearity the schema's (T599). */
export interface FunbgcsMatchView {
  evidenceId: string;
  accession: string;
  metabolite: string | null;
  organism: string | null;
  /** `FunBGCs 2026-10-02+654b43f`: FunBGCs' pinned snapshot, never worded as MIBiG. */
  releaseWords: string;
  rank: number | null;
  /** How the entry's genes are placed: `genbank` (the entry's own record) or `proteins_csv_order` (gene order only). */
  positionBasis: CuratedPositionBasis | null;
  matchedGenes: number | null;
  referenceGenes: number | null;
  oneToOne: number | null;
  /** Whether the rule says it may name the cluster: true (also at the floor), false, or null (not assessable or not recorded). */
  mayName: boolean | null;
  eligibilityWords: string;
  /** BGC Annotate names this entry as the cluster's analogue (`mibig_analogue`). */
  isAnalogue: boolean;
  /** FunBGCeX's own call for the cluster is this entry; null when FunBGCeX called nothing. */
  funbgcexCallIsThisEntry: boolean | null;
  pairs: CuratedPairsView;
  /** How well the pairs keep the BGC's gene order, in words (`collinearityView`), or not recorded. */
  collinearityState: CollinearityState;
  unmatched: FunbgcsUnmatchedGene[];
}

/** The BGC's FunBGCs matches as the page can show them now (the rows are fetched, like the BGC-level rows they are: `useBgcFunbgcsMatches`). */
export type FunbgcsMatchesView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'not_annotated'; note: string }
  | { state: 'none'; note: string }
  | { state: 'matches'; matches: FunbgcsMatchView[] };

export const FUNBGCS_ROWS_LOADING_VIEW: FunbgcsMatchesView = { state: 'loading', note: FUNBGCS_ROWS_LOADING };
export const FUNBGCS_ROWS_NOT_SERVED_VIEW: FunbgcsMatchesView = { state: 'not_served', note: FUNBGCS_ROWS_NOT_SERVED };

export function funbgcsRowsFailed(reason: string): FunbgcsMatchesView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? FUNBGCS_ROWS_FAILED.replace(/:$/, '.') : `${FUNBGCS_ROWS_FAILED} ${why}` };
}

const BASIS_OF_ENTRY: readonly CuratedPositionBasis[] = ['genbank', 'proteins_csv_order'];
const FUNBGCS_FEATURE_TYPE = 'funbgcs_entry_similarity';

function unmatchedGenes(raw: unknown): FunbgcsUnmatchedGene[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(isObject).map((gene) => ({
    order: count(gene.reference_order),
    label: text(gene.reference_gene) ?? text(gene.reference_name) ?? text(gene.reference) ?? 'unnamed gene',
    searchable: typeof gene.searchable === 'boolean' ? gene.searchable : null,
  }));
}

function funbgcsMatchView(row: unknown, analogue: MibigAnalogueView | null): FunbgcsMatchView | null {
  if (!isObject(row) || row.feature_type !== FUNBGCS_FEATURE_TYPE || !isObject(row.qualifiers)) return null;
  const q = row.qualifiers;
  const accession = text(q.funbgcs_accession);
  const evidenceId = text(row.evidence_id);
  if (accession === null || evidenceId === null) return null;
  const release = text(q.funbgcs_release);
  const label = q.label_eligible;
  const mayName = label === true || label === 'borderline' ? true : label === false ? false : null;
  const words = FUNBGCS_MATCH_ELIGIBILITY_WORDS[label === 'borderline' ? 'borderline' : label === true ? 'true' : label === false ? 'false' : 'null'];
  return {
    evidenceId,
    accession,
    metabolite: text(q.metabolite) ?? text(q.representative_metabolite),
    organism: text(q.entry_organism),
    releaseWords: analogueReleaseWords('funbgcs_entry', release, text(q.funbgcs_release_status)),
    rank: count(q.rank),
    positionBasis: BASIS_OF_ENTRY.find((basis) => basis === q.entry_position_basis) ?? null,
    matchedGenes: count(q.ref_genes_matched),
    referenceGenes: count(q.ref_genes_total),
    oneToOne: count(q.similarity_one_to_one),
    mayName,
    eligibilityWords: words,
    isAnalogue: analogue !== null && analogue.state === 'chosen' && analogue.analogue.source === 'funbgcs_entry' && analogue.analogue.accession === accession,
    funbgcexCallIsThisEntry: typeof q.funbgcex_call_is_this_entry === 'boolean' ? q.funbgcex_call_is_this_entry : null,
    pairs: curatedPairs(q.pairs_schema, q.pairs),
    collinearityState: collinearityView(q.collinearity),
    unmatched: unmatchedGenes(q.ref_genes_unmatched),
  };
}

/** The FunBGCs matches among a BGC's BGC-level rows, best first (the row's `rank`, then its accession), or `none`. */
function funbgcsMatchesOf(rows: Record<string, unknown>, bgc: Pick<ConsolidatedBGC, 'annotation'>): FunbgcsMatchesView {
  const analogue = mibigAnalogue(bgc);
  const matches = Object.values(rows)
    .map((row) => funbgcsMatchView(row, analogue))
    .filter((match): match is FunbgcsMatchView => match !== null)
    .sort((a, b) => (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER) || a.accession.localeCompare(b.accession));
  return matches.length === 0 ? { state: 'none', note: FUNBGCS_ROWS_NONE } : { state: 'matches', matches };
}

/** The cluster has no BGC Annotate summary, or one of a run with no annotator: there are no BGC-level rows to read, and the page asks for none. */
export function funbgcsNotAnnotated(bgc?: Pick<ConsolidatedBGC, 'annotation' | 'genes'> | null): FunbgcsMatchesView | null {
  const view = bgcAnnotation(bgc);
  if (view.state === 'annotated') return null;
  return { state: 'not_annotated', note: view.note };
}

/** The FunBGCs matches a dataset itself carries on a BGC's summary (a dataset written before T350 and opened from a file), or `null`: the page asks the server (`useBgcFunbgcsMatches`). */
export function inlineFunbgcsMatches(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): FunbgcsMatchesView | null {
  const summary: unknown = bgc?.annotation;
  if (!isObject(summary) || !('context_rows' in summary)) return null;
  return isObject(summary.context_rows) && bgc ? funbgcsMatchesOf(summary.context_rows, bgc) : null;
}

/** The server's answer to `GET /api/results/annotation-context` for `bgcId` as FunBGCs matches: an answer that is not that body, or is for another BGC, is an error, never matches. */
export function funbgcsMatchesFromResponse(payload: unknown, bgcId: string, bgc: Pick<ConsolidatedBGC, 'annotation'>): FunbgcsMatchesView {
  if (!isObject(payload) || !isObject(payload.context_rows)) return funbgcsRowsFailed('its answer holds no object of evidence rows.');
  if (payload.bgc_id !== bgcId) return funbgcsRowsFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);
  return funbgcsMatchesOf(payload.context_rows, bgc);
}

// ---------------------------------------------------------------------------------------------------------------------
// The BGC's matches to the fungal entries of MIBiG 5.0rc1 (the `mibig_entry_similarity` rows of T480, their pairs and collinearity since T615)
// ---------------------------------------------------------------------------------------------------------------------

/** The cluster has a summary and its BGC-level rows hold no MIBiG 5.0rc1 entry (an entry is a row only when at least two of the cluster's genes are matched to its genes one to one). */
export const MIBIG_ENTRY_ROWS_NONE = `${STEP} recorded no match to a fungal MIBiG entry for this cluster (an entry is a match only when at least two of the cluster's genes are matched to its genes one to one).`;
/** The words of what a MIBiG 5.0rc1 entry's match says of whether it may name the cluster: the rule is T479's, as for a FunBGCs entry. */
export const MIBIG_ENTRY_ELIGIBILITY_WORDS = FUNBGCS_MATCH_ELIGIBILITY_WORDS;

/**
 * One fungal MIBiG 5.0rc1 entry a BGC matches, as the synteny tab draws it: every value is the row's own (T480), its pairs and collinearity the one schema's (T615). The curated
 * MIBiG table holds no gene position, so the entry's genes have an order and no place (`positionBasis` `mibig_protein_order`).
 */
export interface MibigEntryMatchView {
  evidenceId: string;
  accession: string;
  /** The entry's compounds as MIBiG names them, joined; null where it names none. */
  compounds: string | null;
  organism: string | null;
  /** `MIBiG 5.0rc1 (pre-release)`. */
  releaseWords: string;
  rank: number | null;
  /** How the entry's genes are placed: `mibig_protein_order` (the order of its proteins, no position) or null (the curated table did not list the entry). */
  positionBasis: CuratedPositionBasis | null;
  matchedGenes: number | null;
  referenceGenes: number | null;
  oneToOne: number | null;
  mayName: boolean | null;
  eligibilityWords: string;
  /** BGC Annotate names this entry as the cluster's analogue (`mibig_analogue`, source `reference_homology`). */
  isAnalogue: boolean;
  pairs: CuratedPairsView;
  collinearityState: CollinearityState;
}

export type MibigEntryMatchesView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'not_annotated'; note: string }
  | { state: 'none'; note: string }
  | { state: 'matches'; matches: MibigEntryMatchView[] };

export const MIBIG_ENTRY_ROWS_LOADING_VIEW: MibigEntryMatchesView = { state: 'loading', note: FUNBGCS_ROWS_LOADING };
export const MIBIG_ENTRY_ROWS_NOT_SERVED_VIEW: MibigEntryMatchesView = { state: 'not_served', note: FUNBGCS_ROWS_NOT_SERVED };

export function mibigEntryRowsFailed(reason: string): MibigEntryMatchesView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? FUNBGCS_ROWS_FAILED.replace(/:$/, '.') : `${FUNBGCS_ROWS_FAILED} ${why}` };
}

const MIBIG_ENTRY_FEATURE_TYPE = 'mibig_entry_similarity';
const BASIS_OF_MIBIG_ENTRY: readonly CuratedPositionBasis[] = ['mibig_protein_order'];

function mibigEntryMatchView(row: unknown, analogue: MibigAnalogueView | null): MibigEntryMatchView | null {
  if (!isObject(row) || row.feature_type !== MIBIG_ENTRY_FEATURE_TYPE || !isObject(row.qualifiers)) return null;
  const q = row.qualifiers;
  const accession = text(q.mibig_accession);
  const evidenceId = text(row.evidence_id);
  if (accession === null || evidenceId === null) return null;
  const label = q.label_eligible;
  const mayName = label === true || label === 'borderline' ? true : label === false ? false : null;
  const compounds = strings(q.compounds).join('; ');
  return {
    evidenceId,
    accession,
    compounds: compounds === '' ? null : compounds,
    organism: text(q.entry_organism),
    releaseWords: analogueReleaseWords('reference_homology', text(q.mibig_release), text(q.mibig_release_status)),
    rank: count(q.rank),
    positionBasis: BASIS_OF_MIBIG_ENTRY.find((basis) => basis === q.entry_position_basis) ?? null,
    matchedGenes: count(q.ref_genes_matched),
    referenceGenes: count(q.ref_genes_total),
    oneToOne: count(q.similarity_one_to_one),
    mayName,
    eligibilityWords: MIBIG_ENTRY_ELIGIBILITY_WORDS[label === 'borderline' ? 'borderline' : label === true ? 'true' : label === false ? 'false' : 'null'],
    isAnalogue: analogue !== null && analogue.state === 'chosen' && analogue.analogue.source === 'reference_homology' && analogue.analogue.accession === accession,
    // a row in T480's shape has no `pairs_schema`: its pairs are `unknown_schema` and nothing is drawn from them (the page says so)
    pairs: curatedPairs(q.pairs_schema, q.pairs),
    collinearityState: collinearityView(q.collinearity),
  };
}

/** The MIBiG 5.0rc1 entries among a BGC's BGC-level rows, best first (the row's `rank`, then its accession), or `none`. */
function mibigEntryMatchesOf(rows: Record<string, unknown>, bgc: Pick<ConsolidatedBGC, 'annotation'>): MibigEntryMatchesView {
  const analogue = mibigAnalogue(bgc);
  const matches = Object.values(rows)
    .map((row) => mibigEntryMatchView(row, analogue))
    .filter((match): match is MibigEntryMatchView => match !== null)
    .sort((a, b) => (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER) || a.accession.localeCompare(b.accession));
  return matches.length === 0 ? { state: 'none', note: MIBIG_ENTRY_ROWS_NONE } : { state: 'matches', matches };
}

/** The same conditions as `funbgcsNotAnnotated`: the cluster has no summary, or one of a run with no annotator, so there are no rows to read. */
export function mibigEntryNotAnnotated(bgc?: Pick<ConsolidatedBGC, 'annotation' | 'genes'> | null): MibigEntryMatchesView | null {
  const view = bgcAnnotation(bgc);
  if (view.state === 'annotated') return null;
  return { state: 'not_annotated', note: view.note };
}

/** The MIBiG 5.0rc1 matches a dataset itself carries on a BGC's summary (written before T350, opened from a file), or `null`: the page asks the server. */
export function inlineMibigEntryMatches(bgc?: Pick<ConsolidatedBGC, 'annotation'> | null): MibigEntryMatchesView | null {
  const summary: unknown = bgc?.annotation;
  if (!isObject(summary) || !('context_rows' in summary)) return null;
  return isObject(summary.context_rows) && bgc ? mibigEntryMatchesOf(summary.context_rows, bgc) : null;
}

/** The server's answer to `GET /api/results/annotation-context` as MIBiG 5.0rc1 matches: an answer that is not that body, or is for another BGC, is an error, never matches. */
export function mibigEntryMatchesFromResponse(payload: unknown, bgcId: string, bgc: Pick<ConsolidatedBGC, 'annotation'>): MibigEntryMatchesView {
  if (!isObject(payload) || !isObject(payload.context_rows)) return mibigEntryRowsFailed('its answer holds no object of evidence rows.');
  if (payload.bgc_id !== bgcId) return mibigEntryRowsFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);
  return mibigEntryMatchesOf(payload.context_rows, bgc);
}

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
      inlineContextRows: inlineContextRows(bgc),
      mibigAnalogue: mibigAnalogue(bgc) ?? { state: 'not_recorded', note: MIBIG_ANALOGUE_NOT_RECORDED },
      curatedMatch: curatedMatch(bgc) ?? { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED },
      starshipCargo: starshipCargoView(raw.starship_cargo),
      resistanceBlock: resistanceBlockView(raw.resistance_candidates),
      hostLocalization: bgcHostLocalization(bgc),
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

/** The row of one cluster: its summary, or the state that says why it has none (the cluster table's Annotation set draws one row for each cluster of its page, T806). */
export function overviewRow(bgc: Pick<ConsolidatedBGC, 'consolidated_id' | 'consensus_class' | 'annotation' | 'genes'>): OverviewRow {
  const view = bgcAnnotation(bgc);
  const head = { bgcId: bgc.consolidated_id, consensusClass: text(bgc.consensus_class) ?? '' };
  if (view.state === 'annotated') return { state: 'annotated', ...head, summary: view.summary };
  return { state: view.state, ...head, note: view.note };
}

/** The BGC Annotate summaries of `bgcs`, one row per cluster, in the words of the BGC page's tab. Empty `bgcs` is the caller's case. */
export function annotationOverview(bgcs: readonly Pick<ConsolidatedBGC, 'consolidated_id' | 'consensus_class' | 'annotation' | 'genes'>[]): AnnotationOverview {
  const rows: OverviewRow[] = bgcs.map(overviewRow);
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
// A cluster in one cell, and the sample in one card (T368): the pages that list clusters or summarise the sample
// ---------------------------------------------------------------------------------------------------------------------

/**
 * A cluster's summary as one cell of a table that lists clusters (the BGC Explorer, the top hits, the GCF drawer, the classification table).
 * A cluster with no summary has NO sentence in its cell (T436 item 1, board decisions 73 and 84: "Not computed" is not drawn), unless reconciliation,
 * which writes the summaries, FAILED: then `failure` is the short recorded cause (`annotationShortCause`), the one line a failure keeps. `note` is the
 * full sentence the cluster's tab and the step page word.
 */
export type AnnotationCellView =
  | { state: 'not_in_dataset'; note: string; failure: string | null }
  | { state: 'no_annotator'; note: string; failure: null }
  | {
      state: 'annotated';
      genes: number;
      /** `12 genes` / `1 gene`. */
      genesWords: string;
      /** The roles that hold at least one gene, in the vocabulary's order, each with its count. */
      roles: (CountView<AnnotationRole> & { meaning: string })[];
    };

const genesWord = (n: number): string => `${n} ${n === 1 ? 'gene' : 'genes'}`;

/**
 * The cell for one cluster, from the same view as its tab (`bgcAnnotation`): a cluster with no summary is never drawn as a role or a count, and says
 * nothing unless the dataset records that reconciliation failed (`failure`, the recorded short cause with its first letter capitalised). `states` is the
 * run's record of how BGC Annotate ended (`bgcAnnotateStates`); it is required so a caller cannot forget it.
 */
export function annotationCell(bgc: Pick<ConsolidatedBGC, 'annotation' | 'genes'> | null | undefined, states: AnnotateStatesView): AnnotationCellView {
  const view = bgcAnnotation(bgc);
  if (view.state === 'not_in_dataset') {
    const cause = states.state === 'recorded' && states.reconciliation.state === 'failed' ? annotationShortCause(states, 'not_in_dataset') : null;
    return { state: 'not_in_dataset', note: view.note, failure: cause === null ? null : `${cause.charAt(0).toUpperCase()}${cause.slice(1)}` };
  }
  if (view.state === 'no_annotator') return { state: 'no_annotator', note: view.note, failure: null };
  const { summary } = view;
  return {
    state: 'annotated',
    genes: summary.genes,
    genesWords: genesWord(summary.genes),
    roles: summary.roles,
  };
}

/** Does a cell of the BGC Annotate column say anything: a summary, or the recorded cause of a failed reconciliation? The cells draw nothing else (T436 item 1). */
export function annotationCellSays(cell: AnnotationCellView): boolean {
  return cell.state === 'annotated' || cell.failure !== null;
}

/**
 * Does a table that lists `bgcs` draw its BGC Annotate column (T755, board decisions 73 and 84)? Only when some row has something to say: a column in which
 * every cell is empty (a dataset with no BGC Annotate report, a run that ran no annotator) is not drawn, as T431's `explorerColumns` leaves out the optional
 * columns no cluster has a value for. THE one decision of the four tables that list clusters (the BGC Explorer, the dashboard's top hits and the Chemical
 * Classification and Bioactivity & Properties tables): their head, their cells and their empty row's span ask it for the rows they list, so they agree.
 * `metadata` is the dataset's (`bgcAnnotateStates` reads the failed reconciliation from it, as the cell does).
 */
export function annotateColumnShown(bgcs: readonly Pick<ConsolidatedBGC, 'annotation' | 'genes'>[], metadata?: unknown): boolean {
  const states = bgcAnnotateStates(metadata);
  return bgcs.some((bgc) => annotationCellSays(annotationCell(bgc, states)));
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

/** The T481 values of a gene summary as recorded (`docs/bgc_annotate.md` §14.10), unchanged; the views below word them. */
export interface GeneLocalizationRecord {
  /** The summary carries at least one of the seven T481 keys. A dump of a report written before them holds them as null, so this alone does not say they were recorded. */
  keysPresent: boolean;
  top: string | null;
  set: string | null;
  /** The share of the protein DeepLoc's Fast model read, 0 to 1. */
  fractionRead: number | null;
  /** The share is under the policy's minimum (`localization_partial_min_fraction`). */
  partial: boolean | null;
  gpiProxy: string | null;
  secretionClass: string | null;
  secretionReasons: string[];
}

/** A value only one annotator sets: not run on the gene, recorded as none, or the value. */
export type OneAnnotatorValue<T> = { state: 'not_run'; annotator: string } | { state: 'none' } | { state: 'value'; value: T };

/** One EC vote of the EC consensus (P17, T474): the families that support it, its status, the reason and ENZYME's name. */
export interface EcVoteView {
  ec: string;
  /** `accepted`, `single_family` or `rejected`, as recorded. */
  status: string;
  families: string[];
  familyWords: string[];
  reason: string | null;
  enzymeName: string | null;
  /** The evidence rows behind the vote. */
  sources: { family: string; annotator: string; evidenceId: string; ec: string; note: string | null }[];
}

/**
 * The transmembrane count of a gene (T501): a number (`0` is a count), "not run" where `localization` did not search the gene, or NOT ASSESSED
 * where it did and recorded no count (`tm_count` null: no TM source assessed the protein; never read as zero helices). `flagged` is the gene
 * carrying `tm_topology_not_assessed` (DeepTMHMM2 gave the protein no full-length topology and no other source answered); `words` are then
 * the flag's recorded reason, unchanged, after `TM_NOT_ASSESSED_LEAD`, else the fixed sentence `TM_NOT_ASSESSED_WORDS`.
 */
export type TmCountView =
  | { state: 'not_run'; annotator: string }
  | { state: 'not_assessed'; flagged: boolean; words: string }
  | { state: 'value'; value: number };

/** What leads the flag's recorded reason where the drawer shows a count that was never made (the reason follows unchanged). */
export const TM_NOT_ASSESSED_LEAD = 'Not assessed:';

/** A null `tm_count` with no `tm_topology_not_assessed` flag: the report records no transmembrane count for a gene `localization` searched. */
export const TM_NOT_ASSESSED_WORDS = 'Not assessed: no transmembrane count is recorded for this protein.';

/** The short cell caption of a gene whose transmembrane count is not assessed because of the flag. */
export const TM_NOT_ASSESSED_CAPTION = 'TM segments: not assessed';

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
  /** The CAZy families the gene carries, as recorded (T810; `cazyFamiliesView`). */
  cazyFamilies: CazyFamiliesView;
  reactionClass: string | null;
  /** Why a gene at the level E1 has no reaction class: the references it rests on show no activity (T468); null where the function transfers, the gene is not E1 or the report predates the field. */
  functionWithheld: string | null;
  /** The accepted EC numbers (P17); in a report written before the consensus, eggNOG-mapper's unfiltered union (`ecConsensus` false). */
  ec: string[];
  /** Whether `ec` is the EC consensus's (the report records the rule version that decided it). */
  ecConsensus: boolean;
  /** The votes behind `ec`: accepted first, then the ECs fewer families than the minimum support, then the rejected ones. */
  ecVotes: EcVoteView[];
  /** The verdict of the integrity check with the kind of check it is of (T820): `kind` is `null` and `title` "Integrity check" for a record that names none. */
  integrity: OneAnnotatorValue<{ status: string; word: string; meaning: string | null; assessed: boolean | null; degraded: boolean; kind: IntegrityKind | null; title: string; source: IntegrityVerdictSource | null; sourceWords: string | null }>;
  localization: OneAnnotatorValue<string>;
  tmCount: TmCountView;
  /**
   * What the summary records of the localization call and the secretion class (T481). Read through `geneLocalization` and `geneSecretion`,
   * which need the run's record to tell a report that predates the values from a gene that has none.
   */
  localizationRecord: GeneLocalizationRecord;
  /** The gene's virulence block as recorded (T686, policy P19), or `null` when the summary carries none; read through `geneVirulence`. */
  virulenceRecord: VirulenceBlockRecord | null;
  /** The gene's resistance-track block as recorded (T694, policy P6), or `null` when the summary carries none; read through `geneSelfResistance`. */
  selfResistanceRecord: SelfResistanceRecord | null;
  /** The cluster's candidate record for this gene (copy counts, distance, documented target), or `null`: the gene's own block does not carry the compound or the species. */
  clusterCandidate: ResistanceCandidateView | null;
  /** The gene's host-localization block as recorded (T831: where the protein would go inside a PLANT cell), or `null` when the summary carries none; read through `geneHostLocalization`. */
  hostLocalizationRecord: HostLocalizationRecord | null;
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

/**
 * The CAZy families of a gene (T810, the user's decision of 2026-11-18: "both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented"), as `GeneAnnotation.cazy_families`
 * records them: each once, the catalytic families first and the carbohydrate-binding modules after them, in the order the report wrote (the browser sorts nothing and counts nothing).
 * `not_recorded`: the key is null or absent (a report written before T810, or a run in which dbCAN did not run and no family reached the consensus); `families`: the list, empty included
 * (an assessed gene with no CAZy family).
 */
export interface CazyFamiliesView {
  state: 'not_recorded' | 'families';
  /** Every family, in the recorded order. */
  all: string[];
  /** The catalytic families (every family that is not a carbohydrate-binding module), in the recorded order. */
  catalytic: string[];
  /** The carbohydrate-binding modules (`CBM<n>`), in the recorded order. */
  modules: string[];
}

export function cazyFamiliesView(value: unknown): CazyFamiliesView {
  if (!Array.isArray(value)) return { state: 'not_recorded', all: [], catalytic: [], modules: [] };
  const all = value.filter((family): family is string => typeof family === 'string' && family.trim() !== '');
  return { state: 'families', all, catalytic: all.filter((family) => !/^CBM\d/.test(family)), modules: all.filter((family) => /^CBM\d/.test(family)) };
}

function ecVoteViews(value: unknown): EcVoteView[] {
  return (Array.isArray(value) ? value : []).filter(isObject).flatMap((entry) => {
    const ec = text(entry.ec);
    const status = text(entry.status);
    if (ec === null || status === null) return [];
    const families = strings(entry.families);
    return [
      {
        ec,
        status,
        families,
        familyWords: families.map(ecFamilyWord),
        reason: text(entry.reason),
        enzymeName: text(entry.enzyme_name),
        sources: (Array.isArray(entry.sources) ? entry.sources : []).filter(isObject).map((source) => ({
          family: text(source.family) ?? '',
          annotator: text(source.annotator) ?? '',
          evidenceId: text(source.evidence_id) ?? '',
          ec: text(source.ec) ?? '',
          note: text(source.note),
        })),
      },
    ];
  });
}

/** The seven keys T481 added to a gene summary (`GeneAnnotation`, data dictionary §8.B). */
const LOCALIZATION_KEYS = [
  'localization_top',
  'localization_set',
  'localization_fraction_read',
  'localization_partial_sequence',
  'gpi_proxy',
  'secretion_class',
  'secretion_reasons',
] as const;

function geneSummary(raw: Record<string, unknown>, bgcRun: readonly string[], captain?: CaptainWords, bgcRaw?: Record<string, unknown>): GeneSummaryView {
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
  else {
    const integrityKind = isIntegrityKind(raw.integrity_kind) ? raw.integrity_kind : null;
    integrity = {
      state: 'value',
      value: {
        status: integrityValue,
        word: integrityWord(integrityValue),
        meaning: isIntegrity(integrityValue) ? INTEGRITY_MEANINGS[integrityValue] : null,
        assessed: isIntegrity(integrityValue) ? INTEGRITY_ASSESSED[integrityValue] : null,
        degraded: integrityValue === 'degraded',
        kind: integrityKind,
        title: integrityTitle(integrityKind),
        source: isIntegritySource(raw.integrity_source) ? raw.integrity_source : null,
        sourceWords: isIntegritySource(raw.integrity_source) ? INTEGRITY_SOURCE_WORDS[raw.integrity_source] : null,
      },
    };
  }
  const localizationValue = text(raw.localization);
  const localization: GeneSummaryView['localization'] =
    localizationValue !== null
      ? { state: 'value', value: localizationValue }
      : searched.includes('localization')
        ? { state: 'none' }
        : { state: 'not_run', annotator: 'localization' };
  const tm = count(raw.tm_count);
  const notAssessedFlag = flags.find((flag) => flag.flag === 'tm_topology_not_assessed');
  const tmCount: GeneSummaryView['tmCount'] =
    tm !== null
      ? { state: 'value', value: tm }
      : searched.includes('localization')
        ? {
            state: 'not_assessed',
            flagged: notAssessedFlag !== undefined,
            words: notAssessedFlag?.reason ? `${TM_NOT_ASSESSED_LEAD} ${notAssessedFlag.reason}` : TM_NOT_ASSESSED_WORDS,
          }
        : { state: 'not_run', annotator: 'localization' };
  const fraction = count(raw.localization_fraction_read);
  const localizationRecord: GeneLocalizationRecord = {
    keysPresent: LOCALIZATION_KEYS.some((key) => key in raw),
    top: text(raw.localization_top),
    set: text(raw.localization_set),
    fractionRead: fraction !== null && fraction >= 0 && fraction <= 1 ? fraction : null,
    partial: typeof raw.localization_partial_sequence === 'boolean' ? raw.localization_partial_sequence : null,
    gpiProxy: text(raw.gpi_proxy),
    secretionClass: text(raw.secretion_class),
    secretionReasons: strings(raw.secretion_reasons),
  };

  return {
    locusTag: text(raw.locus_tag) ?? '',
    proteinId: text(raw.protein_id),
    role,
    roleWord: roleWord(role),
    roleMeaning: isRole(role) ? ROLE_MEANINGS[role] : null,
    roleMibig: isRole(role) ? ROLE_MIBIG_CATEGORIES[role] : [],
    level,
    levelName: levelNameFor(level, role),
    levelDefinition: isLevel(level) ? LEVEL_DEFINITIONS[level] : null,
    classId,
    classWord: classId === null ? null : captain ? classWordFor(classId, captain) : classWord(classId),
    subclass: text(raw.subclass),
    cazyFamilies: cazyFamiliesView(raw.cazy_families),
    reactionClass: text(raw.reaction_class),
    functionWithheld: text(raw.function_withheld),
    ec: strings(raw.ec),
    ecConsensus: text(raw.ec_rule_version) !== null,
    ecVotes: ecVoteViews(raw.ec_votes),
    integrity,
    localization,
    tmCount,
    localizationRecord,
    virulenceRecord: virulenceBlockRecord(raw.virulence),
    selfResistanceRecord: selfResistanceRecord(raw.self_resistance),
    clusterCandidate: bgcRaw === undefined ? null : clusterCandidateOf(bgcRaw, text(raw.locus_tag) ?? ''),
    hostLocalizationRecord: hostLocalizationRecord(raw.host_localization),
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

/**
 * What a gene's summary is read against: a BGC (its `annotation` summary lists the genes and the annotators that searched them) or, with Gene Prediction, the set of the genes no
 * BGC lists (`outsideBgcGenes`, T614). Only `annotation` is read, as the record it is (`unknown`), and `genes` by `geneColumns`.
 */
export interface GeneScope {
  annotation?: unknown;
  genes?: readonly Pick<GeneFeature, 'locus_tag' | 'annotation'>[] | null;
}

/**
 * One gene of `bgc` as the tab, the gene panel and the drawer show it (and `geneColour.ts` `geneRole` reads its role), or why it has no summary. A caller that shows the gene's protein
 * class passes `captain` (`captainWords(report)`, T634): the class of a starfish YR call is worded for the dataset's input; one that reads a role or a level alone leaves it out.
 */
export function geneAnnotation(
  gene: Pick<GeneFeature, 'locus_tag' | 'annotation'>,
  bgc?: GeneScope | null,
  captain?: CaptainWords,
): GeneAnnotationView {
  const bgcRaw: unknown = bgc?.annotation;
  if (!isObject(bgcRaw)) return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET };
  const bgcRun = strings(bgcRaw.tools_run);
  if (bgcRun.length === 0) return { state: 'no_annotator', note: ANNOTATION_NO_ANNOTATOR };
  const raw: unknown = gene.annotation;
  if (!isObject(raw) || !strings(bgcRaw.locus_tags).includes(gene.locus_tag)) return { state: 'not_in_summary', note: GENE_NOT_IN_SUMMARY };
  return { state: 'annotated', gene: geneSummary(raw, bgcRun, captain, bgcRaw) };
}

// ---------------------------------------------------------------------------------------------------------------------
// A gene's product, where it comes from and the name FunSuite predicts beside it (T509; T475, T476, decision 58 U3)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * `product_source` of a gene that keeps the input file's own product (`PRODUCT_SOURCE_INPUT` of `consolidation/models.py`), of a gene
 * no rung names (`PRODUCT_SOURCE_NONE`) and the prefix of one FunSuite named (`PRODUCT_SOURCE_FUNSUITE_PREFIX`, then the rung that gave
 * the name): `annotationRecord.test.mjs` compares each with `models.py`.
 */
export const PRODUCT_SOURCE_INPUT = 'input_annotation';
export const PRODUCT_SOURCE_NONE = 'none';
export const PRODUCT_SOURCE_FUNSUITE_PREFIX = 'funsuite:';

/** The rung that names a gene after the curated protein name of its syntenic ortholog in a curated match (rule BA-37); a name from any other rung has no such link. */
export const PRODUCT_RUNG_SYNTENIC = 'N1b_syntenic_curated_name';

/** The rung that names a gene after a characterized gene of the same species (rule BA-42): the name and the gene symbol the source records. */
export const PRODUCT_RUNG_CHARACTERIZED = 'N0b_characterized_gene';

/** The rungs of the naming ladder, in order, with the labels of policy P18 (`rungs` of `resources/annotation_policies.yaml`). */
export const PRODUCT_RUNG_LABELS: Readonly<Record<string, string>> = {
  N0_starship_component: 'Starship component name (starfish family)',
  N0b_characterized_gene: 'name of a characterized gene of the same species',
  N1_enzyme_name: 'ENZYME accepted name of the consensus EC',
  N1b_syntenic_curated_name: 'curated name of the syntenic ortholog',
  N2_core_architecture_name: 'core-enzyme architecture name',
  N3_reference_name: 'characterised reference name',
  N4_family_name: 'curated family name',
  N5_ko_definition: 'corroborated KEGG ortholog definition',
  N6_interpro_name: 'InterPro entry name',
  N6a_signed_member_name: 'signed CDD or PANTHER signature name',
  N6b_superfamily_name: 'signed homologous-superfamily name',
  N6c_signature_identifier: 'signature identifier',
  N6d_structure_label_name: 'structural-neighbour label name',
};

/** The source of a product in a few words (the caption under it in a table), by the kind of source. */
export const PRODUCT_SOURCE_SHORT = {
  input_annotation: 'Input annotation',
  funsuite: 'Named by FunSuite',
  none: 'No name found',
} as const;

/** What a source means, in a sentence: the unchanged input label, FunSuite's rung and rule version, or no name at all. */
export const PRODUCT_INPUT_WORDS =
  "Kept from the input annotation, unchanged: the input file annotated this gene with an informative product, and an input product is an identity label, never evidence (decisions 34 and 38).";
export const PRODUCT_NONE_WORDS =
  "No name found. This is FunSuite's word, not the input file's: the input file's label is missing or uninformative and no rung of FunSuite's naming rule (policy P18) names this gene.";
/** An input label that was not kept: the naming rule keeps only an informative one (spec §29). */
export const productNotKeptWords = (label: string): string =>
  `The input file's label, “${label}”, was not kept: the naming rule keeps only an informative input product (spec section 29).`;
export const PRODUCT_INPUT_NO_LABEL = 'The input file gave no product label for this gene.';
/** A gene that keeps its input product and for which no rung of the ladder yields a name: the prediction ran and found none. */
export const PREDICTED_NONE_WORDS = "FunSuite predicts no name for this gene: no rung of the naming rule (policy P18) names it.";
/** The label of a predicted name beside an input-kept product: a prediction, never the gene's product. */
export const PREDICTED_BESIDE_WORDS = "FunSuite's predicted name (a prediction: the gene keeps the input annotation's product)";
export const PREDICTED_SAME_WORDS = "FunSuite's predicted name is the same as the input annotation's product";
export type ProductSourceKind = 'input_annotation' | 'funsuite' | 'none' | 'other';

/** The name FunSuite predicts for a gene (policy P18): the name, the rung that gave it, the rule version and the rows it rests on. */
export interface PredictedProductView {
  name: string;
  /** `funsuite:N4_family_name`, as recorded. */
  source: string;
  /** The rung (`N4_family_name`), or null when the source does not name one. */
  rung: string | null;
  /** The rung's label in policy P18's words (`curated family name`); a rung the mirror does not know is printed as recorded, never mapped. */
  rungWords: string | null;
  ruleVersion: string | null;
  /** The evidence rows behind the name, sorted as recorded; the page shows them from the evidence tables (`geneEvidenceOf`). */
  evidenceIds: string[];
  /** The INSDC `/inference` values that cite the evidence in the GenBank export. */
  inferences: string[];
  /** `is_product`: the gene's product is this name (a FunSuite-named gene); `beside_input`: the gene keeps the input's product and this is a prediction; `same_as_input`: the prediction reads as the input's product. */
  relation: 'is_product' | 'beside_input' | 'same_as_input';
  /** `curated family name (N4_family_name), naming rule version 1`. */
  words: string;
}

/**
 * A gene's product as the gene table, the gene panel, the evidence drawer and the track show it. `name` is always the text to print:
 * BGC Annotate's final product where the report records one, else (`not_recorded`: BGC Annotate has no summary of the gene, or its report
 * was written before T475) the input file's label as it is, or `NO_PRODUCT_RECORDED` where the input gave none: what the views always showed.
 */
export type GeneProductView =
  | { state: 'not_recorded'; name: string; labelText: string }
  | {
      state: 'recorded';
      name: string;
      /** `${name} (${sourceShort})`: the gene's accessible name and the popover. */
      labelText: string;
      kind: ProductSourceKind;
      /** `product_source` as recorded. */
      source: string;
      sourceShort: string;
      sourceWords: string;
      /** The rung and rule version of a FunSuite-named product, in words; null otherwise. */
      namedBy: string | null;
      /** The input file's gene name (FunSuite assigns none), or null. */
      geneName: string | null;
      /** The input file's label of a gene whose product is not it, in the producer's words, or null where the input annotation is the product. */
      inputWords: string | null;
      predicted: PredictedProductView | null;
      /** What to say when the product is the input's and the ladder named nothing; null otherwise. */
      predictedNone: string | null;
    };

function rungWordsOf(rung: string | null): string | null {
  if (rung === null) return null;
  return Object.prototype.hasOwnProperty.call(PRODUCT_RUNG_LABELS, rung) ? PRODUCT_RUNG_LABELS[rung] : rung;
}

function predictedProduct(raw: Record<string, unknown>, product: string): PredictedProductView | null {
  const name = text(raw.predicted_product);
  const source = text(raw.predicted_product_source);
  if (name === null || source === null) return null;
  const rung = source.startsWith(PRODUCT_SOURCE_FUNSUITE_PREFIX) && source.length > PRODUCT_SOURCE_FUNSUITE_PREFIX.length ? source.slice(PRODUCT_SOURCE_FUNSUITE_PREFIX.length) : null;
  const ruleVersion = text(raw.predicted_product_rule_version);
  const rungWords = rungWordsOf(rung);
  const productSource = text(raw.product_source);
  const relation: PredictedProductView['relation'] =
    productSource === source && name === product ? 'is_product' : name === product ? 'same_as_input' : 'beside_input';
  const rungPart = rungWords === null ? source : rung !== null && rungWords !== rung ? `${rungWords} (${rung})` : rungWords;
  return {
    name,
    source,
    rung,
    rungWords,
    ruleVersion,
    evidenceIds: strings(raw.predicted_product_evidence_ids),
    inferences: strings(raw.predicted_product_inferences),
    relation,
    words: ruleVersion === null ? rungPart : `${rungPart}, naming rule version ${ruleVersion}`,
  };
}

/**
 * The product of one gene, from BGC Annotate's summary of it. Nothing is inferred: a gene whose summary records no product (a report
 * written before T475, or no summary) is `not_recorded` and shows the input file's label; a `product_source` that is not
 * `input_annotation`, `none` or `funsuite:<rung>` is shown as recorded; the predicted name is shown only where it was recorded.
 */
export function geneProduct(gene: Pick<GeneFeature, 'product' | 'annotation'>): GeneProductView {
  const input = text(gene.product);
  const raw: unknown = gene.annotation;
  const product = isObject(raw) ? text(raw.product) : null;
  const source = isObject(raw) ? text(raw.product_source) : null;
  if (!isObject(raw) || product === null || source === null) {
    const name = input ?? NO_PRODUCT_RECORDED;
    return { state: 'not_recorded', name, labelText: name };
  }
  const kind: ProductSourceKind =
    source === PRODUCT_SOURCE_INPUT ? 'input_annotation' : source === PRODUCT_SOURCE_NONE ? 'none' : source.startsWith(PRODUCT_SOURCE_FUNSUITE_PREFIX) ? 'funsuite' : 'other';
  const predicted = predictedProduct(raw, product);
  const rung = kind === 'funsuite' && source.length > PRODUCT_SOURCE_FUNSUITE_PREFIX.length ? source.slice(PRODUCT_SOURCE_FUNSUITE_PREFIX.length) : null;
  const namedBy = kind === 'funsuite' ? (predicted?.words ?? rungWordsOf(rung)) : null;
  const rungWords = rungWordsOf(rung);
  const sourceShort = kind === 'other' ? source : kind === 'funsuite' ? `${PRODUCT_SOURCE_SHORT.funsuite}${rungWords ? `: ${rungWords}` : ''}` : PRODUCT_SOURCE_SHORT[kind];
  const sourceWords =
    kind === 'input_annotation'
      ? PRODUCT_INPUT_WORDS
      : kind === 'none'
        ? PRODUCT_NONE_WORDS
        : kind === 'funsuite'
          ? `Named by FunSuite${namedBy ? `: ${namedBy}` : ''}.`
          : `Source as recorded: ${source}.`;
  return {
    state: 'recorded',
    name: product,
    labelText: `${product} (${sourceShort})`,
    kind,
    source,
    sourceShort,
    sourceWords,
    namedBy,
    geneName: text(raw.gene_name),
    inputWords: kind !== 'funsuite' && kind !== 'none' ? null : input === null ? PRODUCT_INPUT_NO_LABEL : productNotKeptWords(input),
    predicted,
    predictedNone: kind === 'input_annotation' && predicted === null ? PREDICTED_NONE_WORDS : null,
  };
}

/**
 * How a gene is named where its locus tag may not be on screen (the track's accessible name and popover, T220, board decision 84): the
 * input file's gene name first and, when the gene has a name of its own, the locus tag after it. A gene with no name (or whose "name" is
 * its locus tag) is named by the locus tag alone and has nothing beside it. The comparison lives here, with the other reads of the
 * input's identity labels (decision 38: a label is shown, never decided on).
 */
export interface GeneIdentityView {
  /** The gene name, else the locus tag. */
  name: string;
  /** The locus tag, for a gene whose name is not it; null otherwise. */
  locusTagBeside: string | null;
  /** `gliZ, AFUA_6G09630`, or the locus tag alone: the start of an accessible name. */
  nameWithLocusTag: string;
}

export function geneIdentity(gene: Pick<GeneFeature, 'gene_name' | 'locus_tag'> & Partial<Pick<GeneFeature, 'annotation'>>): GeneIdentityView {
  const given = geneSymbol(gene)?.name ?? null;
  if (given === null || given === gene.locus_tag) return { name: gene.locus_tag, locusTagBeside: null, nameWithLocusTag: gene.locus_tag };
  return { name: given, locusTagBeside: gene.locus_tag, nameWithLocusTag: `${given}, ${gene.locus_tag}` };
}

// ---------------------------------------------------------------------------------------------------------------------
// The gene symbol of a characterized gene and the sources behind it (T782; rule BA-42, spec section 29 item 16, data dictionary 8.B5)
// ---------------------------------------------------------------------------------------------------------------------

export type GeneSymbolKind = 'input_annotation' | 'swissprot_fungi' | 'funbgcs';

/** The two sources a characterized gene's symbol and product come from, in the words the report's `source` is shown in. */
export const CHARACTERIZED_SOURCE_WORDS: Readonly<Record<string, string>> = { swissprot_fungi: 'Swiss-Prot Fungi', funbgcs: 'FunBGCs' };

/**
 * The name a gene is shown by, written in italics (the fungal convention for a gene symbol): the input file's gene name, else the symbol FunSuite took from a
 * characterized gene of the same species. `transferred` says FunSuite took it; `sourceWords` names the entry (`Swiss-Prot Fungi B0Y565`) and is null for the
 * input's own name. A gene whose name is its locus tag has none.
 */
export interface GeneSymbolView {
  name: string;
  kind: GeneSymbolKind;
  transferred: boolean;
  sourceWords: string | null;
}

/** The symbol of a characterized gene as the summary records it (`gene_symbol` with its source), or null. */
function transferredSymbol(annotation: unknown): GeneSymbolView | null {
  if (!isObject(annotation)) return null;
  const name = text(annotation.gene_symbol);
  const source = text(annotation.gene_symbol_source);
  if (name === null || source === null) return null;
  const at = source.indexOf(':');
  const kind = at > 0 ? source.slice(0, at) : source;
  const accession = at > 0 ? source.slice(at + 1) : '';
  const words = Object.prototype.hasOwnProperty.call(CHARACTERIZED_SOURCE_WORDS, kind) ? CHARACTERIZED_SOURCE_WORDS[kind] : kind;
  return { name, kind: kind === 'funbgcs' ? 'funbgcs' : 'swissprot_fungi', transferred: true, sourceWords: accession ? `${words} ${accession}` : words };
}

export function geneSymbol(gene: Pick<GeneFeature, 'gene_name' | 'locus_tag'> & Partial<Pick<GeneFeature, 'annotation'>>): GeneSymbolView | null {
  const given = text(gene.gene_name);
  if (given !== null && given !== gene.locus_tag) return { name: given, kind: 'input_annotation', transferred: false, sourceWords: null };
  // only where the input gave the gene no name (the exports write the symbol as the gene's name only then)
  if (given !== null) return null;
  const symbol = transferredSymbol(gene.annotation);
  return symbol !== null && symbol.name !== gene.locus_tag ? symbol : null;
}

/**
 * One source that records the gene as a characterized gene of the same species, with its own symbol and product: Swiss-Prot Fungi first, then FunBGCs. The values are the
 * report's, as recorded (`product` verbatim; `name` it without the reference genome's locus tag; the identity and coverages as percentages).
 */
export interface CharacterizedReferenceView {
  source: string;
  sourceWords: string;
  accession: string;
  /** Swiss-Prot's entry name or the FunBGCs cluster. */
  entry: string | null;
  release: string | null;
  symbol: string | null;
  productAsRecorded: string | null;
  name: string | null;
  referenceLocusTags: string[];
  identity: string | null;
  coverage: string | null;
  relation: string | null;
  /** This is the entry the gene's symbol was taken from. */
  givesSymbol: boolean;
  /** This is the entry the gene's product was taken from (rung N0b named the gene). */
  givesProduct: boolean;
}

function percentOf(value: unknown): string | null {
  return typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(1)} %` : null;
}

export function geneCharacterizedReferences(gene: Pick<GeneFeature, 'annotation'>): CharacterizedReferenceView[] {
  const raw: unknown = gene.annotation;
  if (!isObject(raw) || !Array.isArray(raw.characterized_references)) return [];
  const symbolSource = text(raw.gene_symbol_source);
  const named = text(raw.product_source) === `${PRODUCT_SOURCE_FUNSUITE_PREFIX}${PRODUCT_RUNG_CHARACTERIZED}`;
  const product = text(raw.product);
  let productTaken = false;
  const views: CharacterizedReferenceView[] = [];
  for (const item of raw.characterized_references as unknown[]) {
    if (!isObject(item)) continue;
    const source = text(item.source);
    const accession = text(item.accession);
    if (source === null || accession === null) continue;
    const name = text(item.name);
    const givesProduct: boolean = named && !productTaken && name !== null && name === product;
    productTaken = productTaken || givesProduct;
    const q = percentOf(item.q_coverage);
    const t = percentOf(item.t_coverage);
    views.push({
      source,
      sourceWords: Object.prototype.hasOwnProperty.call(CHARACTERIZED_SOURCE_WORDS, source) ? CHARACTERIZED_SOURCE_WORDS[source] : source,
      accession,
      entry: text(item.entry),
      release: text(item.release),
      symbol: text(item.symbol),
      productAsRecorded: text(item.product),
      name,
      referenceLocusTags: strings(item.reference_locus_tags),
      identity: percentOf(item.identity),
      coverage: q !== null && t !== null ? `${q} / ${t}` : null,
      relation: text(item.taxon_relation),
      givesSymbol: symbolSource === `${source}:${accession}`,
      givesProduct,
    });
  }
  return views;
}

/** Does the person's search (any case) match the gene's product: the final one, the predicted name or the input file's label? */
export function geneProductMatches(gene: Pick<GeneFeature, 'product' | 'annotation'>, term: string): boolean {
  const needle = term.toLowerCase();
  if (needle === '') return true;
  const view = geneProduct(gene);
  const input = text(gene.product);
  const texts = view.state === 'recorded' ? [view.name, view.predicted?.name ?? null, input] : [input];
  texts.push(transferredSymbol(gene.annotation)?.name ?? null); // T782: the symbol FunSuite took from a characterized gene of the same species is found too
  return texts.some((value) => value !== null && value.toLowerCase().includes(needle));
}

// ---------------------------------------------------------------------------------------------------------------------
// How the run ended: the annotators and their tools, in the report's words (T432, board decision 52)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * "When a tool as ClassyFire is not able to run, this information must be shown in the web interface. Do not show empty frontend
 * components." (the user, 2026-10-22). The summaries of a gene and of a BGC say which annotators searched them (`tools_run`) and nothing
 * of why one did not: a failed annotator, one the run did not list and the opt-in `cupp` were all "not run (not requested, or failed: the
 * run's report says which)", and the page never read that report. The server's merge now puts the report's tool runs in
 * `metadata.bgc_annotate` of the dataset (`BgcAnnotateStates`, data dictionary §8.O); this section is its ONE reader.
 *
 * - NOTHING IS INFERRED. An annotator is `ran`, `partial`, `failed` or `not_requested` by what its tool runs record, with the reason
 *   the report records for each tool that did not run, unchanged ("The record gives no reason." where it records none). An annotator
 *   the record does not list, and a dataset with no record at all, are `not recorded`: the views then say what they said before (an
 *   annotator "did not run", the cause unknown) and name no cause.
 * - THE OPT-IN `cupp` left out is a choice, not a failure: it is one plain line, never a row. Requested and failed, it is a row.
 * - ONE REASON, SAID ONCE. Annotators whose runs share a state and a reason (twelve left out by one `--annotators` list) are one group.
 */

/** The annotators of `annotation_vocab.yaml` a run has to ask for (`default: false`): `annotationRecord.test.mjs` compares it with the file. */
export const OPT_IN_ANNOTATORS: readonly string[] = ['cupp', 'structure_search'];

/**
 * The annotators that write BGC-level evidence rows (`bgc_rows = True` or `derives_bgc_rows = True` in `bgc_annotate/`; `reference_homology` since
 * T480, whose `mibig_entry_similarity` rows are made from its own gene rows; `curated_match` since T600, whose records are made from the BGC rows of the two before it): the vocabulary's feature types of BGC scope are theirs alone
 * (`annotateStates.test.mjs`). The BGC-level section of the tab names their states when it has no row to show.
 */
export const BGC_LEVEL_ANNOTATORS: readonly string[] = ['antismash_harvest', 'context_ingest', 'reference_homology', 'curated_match'];

/** The words of a tool run's status, and of an annotator rolled up from its tool runs. */
export const TOOL_RUN_WORDS = { done: 'Ran', failed: 'Failed', not_requested: 'Not requested' } as const;
export const ANNOTATOR_STATE_WORDS = { ran: 'Ran', partial: 'Partly ran', failed: 'Failed', not_requested: 'Not requested' } as const;

export type ToolRunStatus = keyof typeof TOOL_RUN_WORDS;
export type AnnotatorStateKind = keyof typeof ANNOTATOR_STATE_WORDS;

/** The sentence for a tool run that did not run and whose report gives no reason (the same sentence as the other steps'). */
export const ANNOTATOR_NO_REASON_RECORDED = 'The record gives no reason.';

/** A dataset with no tool-run record (a sample with no BGC Annotate report, or a file written before T432): no cause is named. */
export const ANNOTATE_STATES_NOT_RECORDED = `The loaded dataset records no ${STEP} tool run, so it cannot say why an annotator did not run: the sample's bgc_annotate/bgc_annotate.json (tool_runs) does.`;

/**
 * A sample the server served with no tool-run record: the merge writes the record whenever the sample has a BGC Annotate report (and refuses to
 * serve one it cannot read), so there is no report. The three-way sentence of a dataset opened from a file is for that dataset only.
 */
export const ANNOTATION_NO_REPORT_FOUND = `The server found no ${STEP} report for this sample: ${STEP} has not run on it (it runs beside ${BESIDE}, so it may still be running).`;

/** One tool run of an annotator, in the report's words. */
export interface AnnotatorToolView {
  tool: string;
  status: ToolRunStatus;
  word: string;
  /** The report's reason for a run that failed or was not requested, unchanged; `null` for a run that is done. */
  reason: string | null;
  version: string | null;
  searched: number | null;
  withRows: number | null;
  /** `12 of 177 proteins with a row` for a run that is done. */
  rowsWords: string | null;
}

/** One annotator, rolled up from its tool runs: `ran` (every tool done), `partial` (some done), `failed` (none done, one failed), `not_requested`. */
export interface AnnotatorStateView {
  annotator: string;
  optIn: boolean;
  kind: AnnotatorStateKind;
  word: string;
  tools: AnnotatorToolView[];
  /** The tools that did not run (failed or not requested), with their reasons. */
  notRun: AnnotatorToolView[];
}

/** Reconciliation's own run (`annotation_reconcile`), which writes the summaries: a failed one leaves the dataset with none. */
export type ReconciliationStateView = { state: 'done' } | { state: 'failed'; reason: string } | { state: 'not_recorded' };

export interface NotPlacedView {
  bgcs: number;
  genes: number;
  first: string;
  words: string;
}

export type AnnotateStatesView =
  | {
      state: 'not_recorded';
      note: string;
      /** The dataset is the server's answer for a sample (not a file): the merge writes the record whenever the sample has a report, so there is none. */
      served: boolean;
    }
  | {
      state: 'recorded';
      /** The report's `status`: `annotated`, or `no_annotator_run`. */
      reportStatus: string;
      /** The vocabulary version the report was written under: the last part of its `reconciliation_version` (`null`: reconciliation recorded none). */
      vocabularyVersion: string | null;
      annotators: AnnotatorStateView[];
      reconciliation: ReconciliationStateView;
      notPlaced: NotPlacedView | null;
    };

export const ANNOTATE_STATES_NOT_RECORDED_VIEW: AnnotateStatesView = { state: 'not_recorded', note: ANNOTATE_STATES_NOT_RECORDED, served: false };

const TOOL_RUN_STATUSES = Object.keys(TOOL_RUN_WORDS);

function toolView(entry: Record<string, unknown>): AnnotatorToolView | null {
  const tool = text(entry.tool);
  const status = text(entry.status);
  if (tool === null || status === null || !TOOL_RUN_STATUSES.includes(status)) return null;
  const run = status as ToolRunStatus;
  const searched = count(entry.keys_searched);
  const withRows = count(entry.keys_with_rows);
  return {
    tool,
    status: run,
    word: TOOL_RUN_WORDS[run],
    reason: run === 'done' ? null : (text(entry.reason) ?? ANNOTATOR_NO_REASON_RECORDED),
    version: text(entry.tool_version),
    searched,
    withRows,
    rowsWords: run === 'done' && searched !== null && withRows !== null ? `${withRows} of ${searched} ${searched === 1 ? 'protein' : 'proteins'} with a row` : null,
  };
}

function annotatorKind(tools: readonly AnnotatorToolView[]): AnnotatorStateKind {
  const done = tools.filter((tool) => tool.status === 'done').length;
  if (done === tools.length) return 'ran';
  if (done > 0) return 'partial';
  return tools.some((tool) => tool.status === 'failed') ? 'failed' : 'not_requested';
}

/**
 * The dataset's record of how BGC Annotate's run ended (`report.metadata`), as the views word it: the annotators in the vocabulary's order
 * (any other after them, in the report's order) with the state of each, reconciliation's run, and the summaries the merge could not place.
 * A record that is not what the server writes is `not_recorded`, never a state; `served` says the dataset is the server's answer for a sample.
 */
export function bgcAnnotateStates(metadata?: unknown, served = false): AnnotateStatesView {
  const raw = isObject(metadata) ? metadata.bgc_annotate : undefined;
  if (!isObject(raw) || !Array.isArray(raw.tool_runs)) return served ? { state: 'not_recorded', note: ANNOTATE_STATES_NOT_RECORDED, served } : ANNOTATE_STATES_NOT_RECORDED_VIEW;
  const byAnnotator = new Map<string, AnnotatorToolView[]>();
  let reconciliation: ReconciliationStateView = { state: 'not_recorded' };
  for (const entry of raw.tool_runs.filter(isObject)) {
    const annotator = text(entry.annotator);
    const view = toolView(entry);
    if (annotator === null || view === null) continue;
    if (annotator === RECONCILE_ANNOTATOR) {
      reconciliation = view.status === 'done' ? { state: 'done' } : { state: 'failed', reason: view.reason ?? ANNOTATOR_NO_REASON_RECORDED };
      continue;
    }
    byAnnotator.set(annotator, [...(byAnnotator.get(annotator) ?? []), view]);
  }
  const order = (name: string) => {
    const at = ANNOTATORS.indexOf(name);
    return at < 0 ? ANNOTATORS.length : at;
  };
  const names = [...byAnnotator.keys()].sort((a, b) => order(a) - order(b));
  const annotators = names.map((annotator): AnnotatorStateView => {
    const tools = byAnnotator.get(annotator) ?? [];
    const kind = annotatorKind(tools);
    return { annotator, optIn: OPT_IN_ANNOTATORS.includes(annotator), kind, word: ANNOTATOR_STATE_WORDS[kind], tools, notRun: tools.filter((tool) => tool.status !== 'done') };
  });
  const placed = isObject(raw.not_placed) ? raw.not_placed : null;
  const bgcs = placed ? (count(placed.bgcs) ?? 0) : 0;
  const genes = placed ? (count(placed.genes) ?? 0) : 0;
  const first = placed ? (text(placed.first) ?? '') : '';
  const notPlaced: NotPlacedView | null =
    placed && bgcs + genes > 0
      ? {
          bgcs,
          genes,
          first,
          words: `${STEP}'s report names ${bgcs} ${bgcs === 1 ? 'BGC' : 'BGCs'} and ${genes} ${genes === 1 ? 'gene' : 'genes'} the loaded dataset does not hold${first === '' ? '' : ` (first: ${first})`}, so those summaries were not placed. Re-run ${STEP} on this ${stepTitle(BGC_MINING)} result.`,
        }
      : null;
  return { state: 'recorded', reportStatus: text(raw.status) ?? '', vocabularyVersion: vocabularyVersionOf(text(raw.reconciliation_version)), annotators, reconciliation, notPlaced };
}

/** The state of one annotator, or `null` when the dataset records none for it (no record at all, or an annotator the report does not list). */
export function annotatorState(view: AnnotateStatesView, annotator: string): AnnotatorStateView | null {
  return view.state === 'recorded' ? (view.annotators.find((entry) => entry.annotator === annotator) ?? null) : null;
}

/** One state of the annotators that did not (fully) run, with the reason said once: the annotators (or `annotator / tool`) that share it. */
export interface AnnotatorStateGroup {
  kind: 'failed' | 'not_requested';
  reason: string;
  /** The members, `eggnog_mapper` for an annotator of one tool and `localization / Phobius` for one tool of an annotator that ran others. */
  members: { annotator: string; tool: string; label: string; partial: boolean }[];
}

/**
 * What the sample's statement lists: the tool runs that did not run, grouped by state and reason (failures first, then those not requested, each
 * in the vocabulary's order). The opt-in annotators left out are not here (`optInLeftOut`); a failed or partly run one is.
 */
export function annotatorStateGroups(view: AnnotateStatesView): AnnotatorStateGroup[] {
  if (view.state !== 'recorded') return [];
  const groups = new Map<string, AnnotatorStateGroup>();
  for (const annotator of view.annotators) {
    if (annotator.optIn && annotator.kind === 'not_requested') continue;
    for (const tool of annotator.notRun) {
      const kind = tool.status === 'failed' ? 'failed' : 'not_requested';
      const reason = tool.reason ?? ANNOTATOR_NO_REASON_RECORDED;
      const key = `${kind}\u0000${reason}`;
      const group = groups.get(key) ?? { kind, reason, members: [] };
      const several = annotator.tools.length > 1;
      group.members.push({ annotator: annotator.annotator, tool: tool.tool, label: several ? `${annotator.annotator} / ${tool.tool}` : annotator.annotator, partial: annotator.kind === 'partial' });
      groups.set(key, group);
    }
  }
  const rank = (kind: AnnotatorStateGroup['kind']) => (kind === 'failed' ? 0 : 1);
  return [...groups.values()].sort((a, b) => rank(a.kind) - rank(b.kind));
}

/**
 * Is there a FAILURE to say about how the run ended: an annotator that failed, a failed reconciliation or summaries the merge could not place (T630, board
 * decision 73: the only things a statement about the annotators keeps)? `AnnotatorStatesPanel` draws exactly these, and the dashboard's card (T755) draws
 * nothing for a sample with no summary unless there is one.
 */
export function hasAnnotatorFailures(view: AnnotateStatesView): boolean {
  return view.state === 'recorded' && (annotatorStateGroups(view).some((group) => group.kind === 'failed') || view.reconciliation.state === 'failed' || view.notPlaced !== null);
}

/** Why a value only one annotator sets is not shown, in the report's words for that annotator. */
export type AnnotatorNotRunView =
  | { state: 'not_recorded' }
  | { state: 'recorded'; kind: AnnotatorStateKind; word: string; reasons: { tool: string; word: string; reason: string }[] };

/** The word a cell prints for an annotator that gave it nothing: `Failed`, `Not requested`, or `Not searched` for one that ran but not on this gene or cluster. */
export const NOT_SEARCHED_WORD = 'Not searched';

/**
 * What a cell, a card or a drawer says for an annotator that did not search the gene or cluster it is about: its recorded state, or
 * `not_recorded` (the dataset records none: the caller says what it said before and names no cause).
 */
export function annotatorNotRun(view: AnnotateStatesView, annotator: string): AnnotatorNotRunView {
  const entry = annotatorState(view, annotator);
  if (entry === null) return { state: 'not_recorded' };
  const word = entry.kind === 'failed' ? TOOL_RUN_WORDS.failed : entry.kind === 'not_requested' ? TOOL_RUN_WORDS.not_requested : NOT_SEARCHED_WORD;
  return { state: 'recorded', kind: entry.kind, word, reasons: entry.notRun.map((tool) => ({ tool: tool.tool, word: tool.word, reason: tool.reason ?? ANNOTATOR_NO_REASON_RECORDED })) };
}

/** The tool runs of one annotator, for a block that names each tool's state (the localization block of a gene's evidence). */
export function annotatorTools(view: AnnotateStatesView, annotator: string): AnnotatorToolView[] | null {
  return annotatorState(view, annotator)?.tools ?? null;
}

/**
 * What the page or the tab says in place of a summary it has none of: the cause the dataset records (reconciliation, which writes the
 * summaries, failed, with its reason; or the summaries could not be placed), else the fixed sentence of the state (`fallback`: the alternatives
 * a dataset with no record can only list). A run that ran no annotator keeps its sentence: the annotators' states follow it.
 */
export function annotationAbsenceNote(view: AnnotateStatesView, state: 'not_in_dataset' | 'no_annotator', fallback: string): string {
  if (state !== 'not_in_dataset') return fallback;
  if (view.state !== 'recorded') return view.served ? ANNOTATION_NO_REPORT_FOUND : fallback;
  if (view.reconciliation.state === 'failed') return `The loaded dataset holds no ${STEP} summary: reconciliation, which writes them, failed. Reason recorded: ${view.reconciliation.reason}`;
  return view.notPlaced?.words ?? fallback;
}

// ---------------------------------------------------------------------------------------------------------------------
// Where a protein goes, as far as it is known: the localization call and the classical-secretion class (T505; spec §14.10)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * T481 (decision 58, comparison rows C04 to C10) put seven values on every gene summary: the top label and the label set of DeepLoc's call, the
 * share of the protein its Fast model read and whether it is under half, the GPI proxy's reading, and the classical-secretion class with its
 * reasons. A reader of `Extracellular` in the localization cell was missing what the R. edulis comparison showed: it is not a secretion call
 * (179 SignalP-negative proteins carried it), and a call made from 12 % of a polyketide synthase looks like one made from the whole protein.
 * This section is the ONE reader of the seven values (`frontendGuidelines.test.mjs`); a view gets the views below, never the record.
 *
 * - THE WORDS are the producer's (`annotationRecord.test.mjs` compares each with `docs/bgc_annotate.md` §14.10): a class's meaning is its row
 *   of the spec's table, a reason is the spec's sentence for it, and the labels the page prints for them are the ones the spec lists. A value
 *   this build does not know (a newer vocabulary) is printed as recorded.
 * - THREE STATES, as every value only one annotator sets (T432): `not_run` (SignalP, or the localization annotator, did not search the gene: the
 *   state it recorded is said), `value`, and `not_recorded`, a report written before vocabulary 1.9.0. The server dumps such a report through the
 *   current model, so the keys are there as null and the gene would read as "SignalP did not run": the vocabulary version in the report's
 *   `reconciliation_version` is what tells them apart. Never "none found" for a value that was not recorded.
 * - THE SECRETION CLASS IS A HINT (E4): it sets no role and no level, and DeepLoc's `Extracellular` is reported apart from it, never merged.
 */

/** The vocabulary version that added the T481 values to a gene summary (`annotation_vocab.yaml`, 1.9.0): a report written under an earlier one holds none. */
export const LOCALIZATION_VOCABULARY_VERSION = '1.9.0';

/** The classes of the classical-secretion class, strongest claim first (spec §14.10's table, `resources/annotation_policies.yaml` `secretion.classes`). */
export const SECRETION_CLASSES: readonly SecretionClass[] = [
  'classical',
  'sp_retained',
  'topology_not_assessed',
  'gpi_not_assessed',
  'targetp_only',
  'deeploc_extracellular_only',
  'not_secreted',
];

/** How the page names a class (spec §14.10, "The web's words"). */
export const SECRETION_CLASS_WORDS: Readonly<Record<SecretionClass, string>> = {
  classical: 'Classical secretion',
  sp_retained: 'Signal peptide retained',
  topology_not_assessed: 'Topology not assessed',
  gpi_not_assessed: 'GPI anchor not assessed',
  targetp_only: 'TargetP signal peptide only',
  deeploc_extracellular_only: 'DeepLoc Extracellular only',
  not_secreted: 'Not secreted',
};

/** What a class means: the "Meaning" cell of its row in spec §14.10's table, its backticks left out. */
export const SECRETION_CLASS_MEANINGS: Readonly<Record<SecretionClass, string>> = {
  classical:
    "a SignalP Sec/SPI signal peptide, no TM_HELIX of the TM source (the one tm_count uses) starting after the signal peptide's end, no ER-retention [HKR]DEL, no GPI proxy, and each of these assessed",
  sp_retained: 'a signal peptide and a reason: tm_helix_after_signal_peptide, er_retention_signal, gpi_anchor_proxy (the proxy usable and positive)',
  topology_not_assessed:
    'a signal peptide, no reason against, and the helix half not assessed: deeptmhmm2_no_full_length_topology (a tm_topology_check row and no other TM source answering the protein) or no_tm_source_run',
  gpi_not_assessed:
    'the same, topology assessed, and the GPI half not: gpi_proxy_not_used (never measured, measured under another model or release, or PPV under the minimum) or deeploc_not_run',
  targetp_only: 'no SignalP signal peptide, TargetP 2.0 calls one (targetp_disagrees_with_signalp): a second opinion, never classical',
  deeploc_extracellular_only: 'no SignalP signal peptide, DeepLoc called Extracellular',
  not_secreted: 'no SignalP signal peptide and no DeepLoc Extracellular call',
};

/** How the page words each reason of a class (spec §14.10, "The web's words"): the sentence after "because". */
export const SECRETION_REASON_WORDS: Readonly<Record<SecretionReason, string>> = {
  tm_helix_after_signal_peptide: 'a transmembrane helix starts after the signal peptide',
  er_retention_signal: 'the protein ends in an ER-retention signal, [HKR]DEL',
  gpi_anchor_proxy: "the GPI proxy is positive: a signal peptide and DeepLoc's membrane type Lipid anchor",
  no_tm_source_run: 'no transmembrane source ran (DeepTMHMM2 or Phobius), so helices after the signal peptide are not assessed',
  deeptmhmm2_no_full_length_topology: 'DeepTMHMM2 gave this protein no full-length topology, so helices after the signal peptide are not assessed',
  deeploc_not_run: 'DeepLoc did not run, so the GPI proxy was not read',
  gpi_proxy_not_used: 'the GPI proxy is not used (never measured, measured under another DeepLoc model or release, or its PPV is under the minimum)',
  targetp_disagrees_with_signalp: 'SignalP 6 and TargetP 2.0 disagree on whether the protein has a signal peptide',
};

/** A call whose every label does not apply to a fungal cell (spec §14.10: a Plastid row, hint E5). */
export const LOCALIZATION_PLASTID_NOTE = 'DeepLoc called only a localization that does not apply to a fungal cell (a Plastid row, hint E5), so no top label or label set is recorded.';

/** The dataset carries no secretion record of the run (an older server, or a dataset opened from a file written before it). */
export const SECRETION_RECORD_NOT_IN_DATASET = "The loaded dataset carries no record of the run's secretion calibration (metadata.reconciliation.secretion).";

/** The vocabulary version of a report: the last of the three parts of its `reconciliation_version`, `<sha256 of policies>-<sha256 of class map>-<vocabulary version>`. */
export function vocabularyVersionOf(reconciliationVersion: string | null): string | null {
  if (reconciliationVersion === null) return null;
  const parts = reconciliationVersion.split('-');
  const last = parts[parts.length - 1];
  return parts.length === 3 && /^\d+(\.\d+)*$/.test(last) ? last : null;
}

/** Is dotted version `a` older than `b`? */
export function versionBefore(a: string, b: string): boolean {
  const left = a.split('.').map(Number);
  const right = b.split('.').map(Number);
  for (let index = 0; index < Math.max(left.length, right.length); index += 1) {
    const x = left[index] ?? 0;
    const y = right[index] ?? 0;
    if (x !== y) return x < y;
  }
  return false;
}

/** The sentence for a gene whose report does not hold the T481 values; `vocabulary` is the report's version when it records one. */
export function localizationNotRecorded(vocabulary: string | null): string {
  return vocabulary !== null && versionBefore(vocabulary, LOCALIZATION_VOCABULARY_VERSION)
    ? `Not recorded: this report was written under vocabulary ${vocabulary}, before ${LOCALIZATION_VOCABULARY_VERSION} added the top label, the label set, the share of the sequence read and the secretion class.`
    : `Not recorded: this gene's summary carries none of the values vocabulary ${LOCALIZATION_VOCABULARY_VERSION} added (top label, label set, share of the sequence read, secretion class).`;
}

/** Are the T481 values recorded for this gene? A report written under an earlier vocabulary is not, whatever its dump holds; with no version recorded, the keys decide. */
function localizationRecorded(record: GeneLocalizationRecord, states: AnnotateStatesView): { recorded: boolean; vocabulary: string | null } {
  const vocabulary = states.state === 'recorded' ? states.vocabularyVersion : null;
  if (vocabulary !== null && versionBefore(vocabulary, LOCALIZATION_VOCABULARY_VERSION)) return { recorded: false, vocabulary };
  return { recorded: record.keysPresent, vocabulary };
}

/**
 * A fraction as the template summary words it: `{100 * fraction:.0f}` of Python's format, which rounds an exact half to the even number
 * (0.125 is 12 %, 0.375 is 38 %), where `Math.round` goes up.
 */
export function percentOfSequence(fraction: number): number {
  const scaled = 100 * fraction;
  const floor = Math.floor(scaled);
  if (scaled - floor === 0.5) return floor % 2 === 0 ? floor : floor + 1;
  return Math.round(scaled);
}

const NONE_APPLICABLE = /^none applicable \((.+) only\)$/;

export interface LocalizationDetailView {
  /** `localization` as recorded: the called labels, most probable first, or `none applicable (Plastid only)`. */
  value: string;
  plastidOnly: boolean;
  /** The label of the highest probability; `null` for a call that applies to no fungal cell. */
  top: string | null;
  /** The called labels, sorted alphabetically (`localization_set`, `; `-joined as recorded) and as a list. */
  set: string | null;
  labels: string[];
  fractionRead: number | null;
  /** `46% of the sequence`: the share DeepLoc's Fast model read. */
  shareWords: string | null;
  partial: boolean;
  /** `From 46% of the sequence`, for a call from under the policy's minimum share. */
  partialWords: string | null;
}

export type LocalizationDetail = { state: 'not_recorded'; note: string } | { state: 'recorded'; detail: LocalizationDetailView };

/**
 * The T481 detail of a gene's localization call, or `null` when the gene has no call (its `localization` is `not_run` or `none`: the cell says
 * which, T432). `not_recorded` for a report written under a vocabulary before 1.9.0: the call is shown as it was and nothing is added to it.
 */
export function geneLocalization(gene: GeneSummaryView, states: AnnotateStatesView): LocalizationDetail | null {
  if (gene.localization.state !== 'value') return null;
  const { recorded, vocabulary } = localizationRecorded(gene.localizationRecord, states);
  if (!recorded) return { state: 'not_recorded', note: localizationNotRecorded(vocabulary) };
  const record = gene.localizationRecord;
  const value = gene.localization.value;
  const share = record.fractionRead === null ? null : `${percentOfSequence(record.fractionRead)}% of the sequence`;
  const partial = record.partial === true;
  return {
    state: 'recorded',
    detail: {
      value,
      plastidOnly: NONE_APPLICABLE.test(value),
      top: record.top,
      set: record.set,
      labels: record.set === null ? [] : record.set.split('; '),
      fractionRead: record.fractionRead,
      shareWords: share,
      partial,
      partialWords: partial && share !== null ? `From ${share}` : null,
    },
  };
}

export interface SecretionReasonView {
  reason: string;
  words: string;
}

export interface SecretionValueView {
  /** The class as recorded and the page's words for it (the id itself for one this build does not know). */
  klass: string;
  word: string;
  meaning: string | null;
  reasons: SecretionReasonView[];
  /** `deeploc_extracellular_only`: reported apart from the classical class, never merged. */
  reportedApart: boolean;
  /** The GPI proxy's reading, recorded whether or not the proxy decides: `positive` or `negative`. */
  gpiProxy: string | null;
}

export type SecretionView =
  | { state: 'not_recorded'; note: string }
  /** SignalP (`tool` set), or the localization annotator itself (`tool` null: it did not search the gene), gave the gene no class. */
  | { state: 'not_run'; annotator: string; tool: string | null }
  | { state: 'value'; secretion: SecretionValueView };

const isSecretionClass = (value: string): value is SecretionClass => (SECRETION_CLASSES as readonly string[]).includes(value);
const isSecretionReason = (value: string): value is SecretionReason => value in SECRETION_REASON_WORDS;

/** The tool whose absence leaves a gene with no secretion class: SignalP (`secretion.signal_peptide.tool` of the policies). */
export const SECRETION_TOOL = 'SignalP';

/**
 * The words of one reason. `gpi_proxy_not_used` is three cases in one word (never measured, measured under another DeepLoc model or release, PPV under
 * the minimum): where the dataset records exactly one case of the proxy not being used, the reason is that sentence of the run, unchanged
 * (`metadata.reconciliation.secretion.gpi_proxy.genes_by_usability`, `not used: <why>`); with none or several it is the page's generic sentence, and
 * the run's own sentences are listed under the proxy's reading.
 */
export function secretionReasonWords(reason: string, record: SecretionRecordView): string {
  if (!isSecretionReason(reason)) return reason;
  if (reason === 'gpi_proxy_not_used' && record.state === 'recorded' && record.proxy !== null) {
    const notUsed = record.proxy.usability.filter((entry) => entry.sentence.startsWith(NOT_USED_PREFIX));
    if (notUsed.length === 1) return `the GPI proxy is not used: ${notUsed[0].sentence.slice(NOT_USED_PREFIX.length)}`;
  }
  return SECRETION_REASON_WORDS[reason];
}

/** The prefix the run gives the sentence of a case in which the proxy was not used (`reconcile._secretion_summary`: `"used: "` / `"not used: "`). */
const NOT_USED_PREFIX = 'not used: ';

/** A gene's classical-secretion class, its reasons and the GPI proxy's reading, in the three states above. */
export function geneSecretion(gene: GeneSummaryView, states: AnnotateStatesView, run: SecretionRecordView = NO_SECRETION_RECORD): SecretionView {
  const { recorded, vocabulary } = localizationRecorded(gene.localizationRecord, states);
  if (!recorded) return { state: 'not_recorded', note: localizationNotRecorded(vocabulary) };
  const record = gene.localizationRecord;
  if (record.secretionClass === null) return { state: 'not_run', annotator: 'localization', tool: gene.searched.includes('localization') ? SECRETION_TOOL : null };
  const klass = record.secretionClass;
  return {
    state: 'value',
    secretion: {
      klass,
      word: isSecretionClass(klass) ? SECRETION_CLASS_WORDS[klass] : klass,
      meaning: isSecretionClass(klass) ? SECRETION_CLASS_MEANINGS[klass] : null,
      reasons: record.secretionReasons.map((reason) => ({ reason, words: secretionReasonWords(reason, run) })),
      reportedApart: klass === 'deeploc_extracellular_only',
      gpiProxy: record.gpiProxy,
    },
  };
}

/** The calibration of the GPI proxy as the run recorded it (`metadata.reconciliation.secretion.gpi_proxy.calibration`). */
export interface GpiCalibrationView {
  set: string | null;
  model: string | null;
  version: string | null;
  measuredOn: string | null;
  positives: number | null;
  negatives: number | null;
  sensitivity: number | null;
  ppv: number | null;
  /** One sentence: `PPV 0.82, sensitivity 0.97 (extended set: 36 positives, 300 negatives; DeepLoc 2.1 Fast; measured on 2026-10-29)`. */
  words: string;
}

export interface GpiProxyRecordView {
  minimumPpv: number | null;
  /** `null`: the report records a proxy that was never measured. */
  calibration: GpiCalibrationView | null;
  /** The run's own sentences on the proxy's use, `used: ...` / `not used: ...`, each with the genes it concerned. */
  usability: { sentence: string; genes: number }[];
}

export type SecretionRecordView =
  | { state: 'not_in_dataset'; note: string }
  | {
      state: 'recorded';
      /** The GPI proxy's record; `null` when the dataset carries a secretion record without one. */
      proxy: GpiProxyRecordView | null;
      /** The share of the protein under which a localization call is partial (`localization.partial_sequence_min_fraction`), 0 to 1. */
      partialMinFraction: number | null;
    };

/** The run's secretion record of a dataset that carries none. */
const NO_SECRETION_RECORD: SecretionRecordView = { state: 'not_in_dataset', note: SECRETION_RECORD_NOT_IN_DATASET };

const decimals = (value: number, digits: number): string => value.toFixed(digits);

function calibrationView(raw: Record<string, unknown>): GpiCalibrationView {
  const set = text(raw.set);
  const model = text(raw.deeploc_model);
  const version = text(raw.deeploc_version);
  const measuredOn = text(raw.measured_on);
  const positives = count(raw.positives);
  const negatives = count(raw.negatives);
  const sensitivity = count(raw.sensitivity);
  const ppv = count(raw.ppv);
  const parts = [
    set === null ? null : `${set} set`,
    positives !== null && negatives !== null ? `${positives} positives, ${negatives} negatives` : null,
    model === null ? null : `DeepLoc ${version === null ? '' : `${version} `}${model}`,
    measuredOn === null ? null : `measured on ${measuredOn}`,
  ].filter((part): part is string => part !== null);
  const measures = [ppv === null ? null : `PPV ${decimals(ppv, 2)}`, sensitivity === null ? null : `sensitivity ${decimals(sensitivity, 2)}`].filter((part): part is string => part !== null);
  return {
    set,
    model,
    version,
    measuredOn,
    positives,
    negatives,
    sensitivity,
    ppv,
    words: `${measures.join(', ')}${parts.length > 0 ? ` (${parts.join('; ')})` : ''}`.trim(),
  };
}

/**
 * The run's record of the GPI proxy (`metadata.reconciliation.secretion` of the dataset, the server's pass-through of the report's own): the minimum
 * PPV it must reach, the calibration it was measured with and the run's sentence for each case of its use. Nothing is computed here; a record that
 * is not what reconciliation writes is `not_in_dataset`.
 */
export function secretionRecord(metadata?: unknown): SecretionRecordView {
  const reconciliation = isObject(metadata) ? metadata.reconciliation : undefined;
  const secretion = isObject(reconciliation) ? reconciliation.secretion : undefined;
  if (!isObject(secretion)) return NO_SECRETION_RECORD;
  const proxy = secretion.gpi_proxy;
  const localization = secretion.localization;
  const minimum = isObject(localization) ? count(localization.partial_sequence_min_fraction) : null;
  const usability =
    isObject(proxy) && isObject(proxy.genes_by_usability)
      ? Object.entries(proxy.genes_by_usability).flatMap(([sentence, genes]) => (typeof genes === 'number' && Number.isFinite(genes) ? [{ sentence, genes }] : []))
      : [];
  return {
    state: 'recorded',
    proxy: isObject(proxy) ? { minimumPpv: count(proxy.minimum_ppv), calibration: isObject(proxy.calibration) ? calibrationView(proxy.calibration) : null, usability } : null,
    partialMinFraction: minimum !== null && minimum >= 0 && minimum <= 1 ? minimum : null,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The virulence axis and the Starship position (T686's contract, read since T687; `docs/bgc_annotate.md` §32.11, data dictionary §8.B3, §8.E22, §8.O)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * Policy P19 (T686, board decision 79) records, for each gene, a virulence statement BESIDE its role, never in its place (`GeneAnnotation.virulence`), and, for each BGC, where it lies in its Starship
 * element (`BgcAnnotationSummary.starship_cargo`, a position). This section is the ONE reader of both, and of the run's record of the axis (`metadata.reconciliation.virulence`): a view gets the
 * views below, never the record (`frontendGuidelines.test.mjs` fails a read of `.virulence` or `.starship_cargo` anywhere else).
 *
 * - THE WORDS of the association are fixed by the card (T687 item 2) and checked against it by `annotationRecord.test.mjs`. `supported`, `candidate` and `tested_negative` are a statement the
 *   cell writes; `none` and `null` (not assessed) are the block's values, said in the evidence drawer and nowhere else: a column or a cell nothing fills is not drawn (board decision 73, the
 *   user's decision 80 for this panel). `candidate` is "Virulence candidate" (the user dropped the card's "(prediction only)" on 2026-11-05: a candidate can rest on a curated reference the release gate withholds); the evidence kinds and the level beside it say what the candidate rests on, in the producer's words.
 * - THE HOST CONTEXT is a value of the run (`HOST_CONTEXT_WORDS`, the launcher's words). Why a tool that needs a declared host did not run ("Not requested", with the reason the report records,
 *   verbatim) is in a tooltip and on the About page, never a sentence of the page (decision 80); a tool that FAILED is the existing annotator-failure line.
 * - THE EFFECTOR CHIP is the plant track's alone: `effector_candidate` is true only there (the concept has no reference material on the animal track: 0 of 372 mammalian-host PHI-base interactions
 *   are effector-labelled), and the view draws it only when the block's host track is `plant` or `both` too.
 * - A TESTED NEGATIVE IS EVIDENCE AGAINST: shown as such with its species and PubMed id in the drawer, its row always, never omitted. Since T814 the gene table's cell writes only a claim that matters
 *   (`VIRULENCE_CELL_LEVELS`): a tested negative alone, like a candidate at E4, is not in it.
 * - A STARSHIP POSITION is a position: "Lies within Starship element <id> (<family>)" with the containment word, and nothing about how a gene or a cluster got there (a single assembly cannot show it).
 */

/** The four assessed values of `VirulenceAnnotation.association`, strongest claim first. */
export const VIRULENCE_ASSOCIATIONS: readonly VirulenceAssociation[] = ['supported', 'candidate', 'tested_negative', 'none'];

/** The page's words for each association (the card T687, item 2). */
export const VIRULENCE_ASSOCIATION_WORDS: Readonly<Record<VirulenceAssociation, string>> = {
  supported: 'Virulence-associated (curated or family evidence)',
  candidate: 'Virulence candidate',
  tested_negative: 'Tested, no virulence phenotype',
  none: 'No virulence evidence',
};

/**
 * The levels at which a claim is written in the gene table's Virulence cell (the user, 2026-11-20: "Should show information and predictions that really matters"). A `supported` association, or a
 * `candidate` whose strongest positive row reaches one of them (a curated family, or a near-identical PHI-base hit on the plant track: VX-2, VX-3), is in the cell; a candidate at E4 (a classifier
 * call, or a PHI-base homologue with no calibrated floor) and a tested negative (no floor is reliable for one, VX-2) are not: they stay in the gene's evidence drawer, never omitted there. E3 is
 * `policies:P19.supported_max_level`, the strongest level a claim the run can grade `supported` rests on.
 */
export const VIRULENCE_CELL_LEVELS: readonly EvidenceLevel[] = ['E1', 'E2', 'E3'];

/** The Virulence column's heading tooltip: what it lists and where the rest is. */
export const VIRULENCE_COLUMN_TITLE = 'Claims at E1–E3 only (a curated virulence family or a calibrated PHI-base hit). Weaker evidence and tested negatives are in each gene\'s evidence.';

/** `association: null`: no annotator of the axis finished in the run (the block then records a Starship position alone). */
export const VIRULENCE_NOT_ASSESSED_WORDS = 'Not assessed';

/** The separate chip of the plant track (`effector_candidate` true), and its tooltip. */
export const EFFECTOR_CANDIDATE_WORDS = 'Effector candidate';
export const EFFECTOR_CANDIDATE_TITLE =
  'Plant track: an effector-specific family on a classically secreted protein. A candidate, not an effector call; it sets no role and no level.';

/** The evidence kinds of `VirulenceAnnotation.evidence_kinds` (`VirulenceEvidenceKind`), as the page names them. */
export const VIRULENCE_KIND_WORDS: Readonly<Record<VirulenceEvidenceKind, string>> = {
  curated_reference: 'Curated reference',
  family: 'Curated family',
  classifier: 'Classifier',
  secretion: 'Secretion',
  cargo_position: 'Starship position',
};

/** A positive association that also has a tested-negative row: the cell's short words and the drawer's sentence (the row itself is evidence against, listed in the drawer). */
export const VIRULENCE_ALSO_NEGATIVE_WORDS = 'Also tested negative (evidence against)';
export const VIRULENCE_ALSO_NEGATIVE_DETAIL = 'A tested negative also exists (evidence against); its row is listed below.';

/** What a family's role is: a property of its curated entry (spec §32.7), not a function of the protein that carries the domain. */
export const VIRULENCE_FAMILY_ROLE_TITLE = 'A property of the family entry, not a function of this protein.';

/** What the evidence drawer's section opens with: the axis is a property beside the role. */
export const VIRULENCE_BESIDE_ROLE_WORDS = 'Recorded beside the role: it sets no role, protein class, reaction class, EC number or evidence level of this gene.';

/**
 * What the section opens with for a gene whose association is `supported` and whose role is `virulence` (T827; policy P19's role move, T826): the statement gives the role, and nothing else of the gene. A gene
 * whose association is supported but whose role is another one (transport, regulation ... a role P19 never replaces) keeps the words above.
 */
export const VIRULENCE_GIVES_ROLE_WORDS = 'This gene has the role virulence because its association is supported (P19). It sets no protein class, reaction class, EC number or evidence level.';

/** The opening words of the virulence section of the gene whose block says `association` and whose role is `role`. */
export const virulenceRoleWords = (association: string | null, role: string | null): string => (association === 'supported' && role === 'virulence' ? VIRULENCE_GIVES_ROLE_WORDS : VIRULENCE_BESIDE_ROLE_WORDS);

/** The statement of the animal track: no host-matched effector predictor exists for human and animal pathogens (the review of the pack, §5.5-§5.7; the host-context chip's tooltip and the About page). */
export const VIRULENCE_TWO_TRACK_WORDS =
  'Plant and animal hosts are different tracks. No validated host-matched effector predictor exists for human or animal-pathogenic fungi: on the animal track the evidence shown is curated-reference and family evidence.';

/** The lead of a gated tool's line in the host-context tooltip: the reason the report records follows unchanged. */
export const VIRULENCE_NOT_REQUESTED_LEAD = 'Not requested — ';

const VIRULENCE_FEATURE_KINDS: Readonly<Record<string, VirulenceEvidenceKind>> = {
  phi_hit: 'curated_reference',
  virulence_family: 'family',
  effector_prediction: 'classifier',
  virulence_prediction: 'classifier',
  starship_cargo_position: 'cargo_position',
};

const isVirulenceAssociation = (value: unknown): value is VirulenceAssociation => typeof value === 'string' && (VIRULENCE_ASSOCIATIONS as readonly string[]).includes(value);

/** A gene's `virulence` block as the summary records it, field for field (a view words it; `geneVirulence`). */
export interface VirulenceBlockRecord {
  association: string | null;
  associationLevel: string | null;
  evidenceKinds: string[];
  hostTrack: string | null;
  effectorCandidate: boolean | null;
  predictedRole: string | null;
  referencePhenotype: string | null;
  referenceSpecies: string | null;
  referenceHostKingdom: string | null;
  referencePubmed: string | null;
  conflictsWithTestedNegative: boolean | null;
  independentSupports: number | null;
  correlatedEvidenceIds: string[];
  associationWithheld: string | null;
  levelRaisedBySecretion: string | null;
  cargoElementId: string | null;
  cargoElementFamily: string | null;
  cargoAssemblyAccession: string | null;
  evidenceIds: string[];
  summary: string;
  ruleVersion: string;
  method: string;
}

function virulenceBlockRecord(raw: unknown): VirulenceBlockRecord | null {
  if (!isObject(raw)) return null;
  return {
    association: text(raw.association),
    associationLevel: text(raw.association_level),
    evidenceKinds: strings(raw.evidence_kinds),
    hostTrack: text(raw.host_track),
    effectorCandidate: typeof raw.effector_candidate === 'boolean' ? raw.effector_candidate : null,
    predictedRole: text(raw.predicted_virulence_role),
    referencePhenotype: text(raw.reference_phenotype),
    referenceSpecies: text(raw.reference_species),
    referenceHostKingdom: text(raw.reference_host_kingdom),
    referencePubmed: text(raw.reference_pubmed),
    conflictsWithTestedNegative: typeof raw.conflicts_with_tested_negative === 'boolean' ? raw.conflicts_with_tested_negative : null,
    independentSupports: count(raw.independent_supports),
    correlatedEvidenceIds: strings(raw.correlated_evidence_ids),
    associationWithheld: text(raw.association_withheld),
    levelRaisedBySecretion: text(raw.level_raised_by_secretion),
    cargoElementId: text(raw.cargo_element_id),
    cargoElementFamily: text(raw.cargo_element_family),
    cargoAssemblyAccession: text(raw.cargo_assembly_accession),
    evidenceIds: strings(raw.evidence_ids),
    summary: text(raw.summary) ?? '',
    ruleVersion: text(raw.rule_version) ?? '',
    method: text(raw.method) ?? '',
  };
}

/** The phenotype, the pathogen, the host kingdom and the PubMed id of a PHI-base claim in one line: `reduced virulence in Verticillium dahliae (plant host), PubMed 29177887`. */
export function virulenceReferenceWords(phenotype: string | null, species: string | null, hostKingdom: string | null, pubmed: string | null): string | null {
  const parts = [phenotype, species === null ? null : `in ${species}`, hostKingdom === null ? null : `(${hostKingdom} host)`].filter((part): part is string => part !== null);
  const head = parts.join(' ');
  if (head === '' && pubmed === null) return null;
  return pubmed === null ? head : head === '' ? `PubMed ${pubmed}` : `${head}, PubMed ${pubmed}`;
}

export interface VirulenceKindView {
  key: string;
  word: string;
}

export interface VirulenceBlockView {
  /** The recorded association when this build knows it (`supported`, `candidate`, `tested_negative`, `none`); `null` for not assessed or a value it does not. */
  association: VirulenceAssociation | null;
  /** The page's words: the card's table, "Not assessed" for `null`, a value this build does not know as recorded. */
  word: string;
  /** A statement of the block: supported, candidate or tested negative (the drawer words it). */
  claims: boolean;
  /** A claim strong enough for the gene table's cell: supported, or a candidate at `VIRULENCE_CELL_LEVELS`. */
  strong: boolean;
  /** What the cell says the claim rests on: the virulence family (`predicted_virulence_role`), else the PHI-base claim behind it; `null` when neither is recorded. */
  basisWords: string | null;
  /** The level of the strongest positive row on the axis (not the gene's `level`); `null` unless supported or candidate. */
  level: string | null;
  levelWords: string | null;
  kinds: VirulenceKindView[];
  hostTrack: string | null;
  hostTrackWords: string | null;
  /** The chip "Effector candidate": `effector_candidate` true on the plant track (the host track plant or both), never elsewhere. */
  effectorChip: boolean;
  predictedRole: string | null;
  /** The PHI-base claim behind the association, in one line. */
  referenceWords: string | null;
  /** `Evidence against: <the claim>` for a gene whose association is a tested negative. */
  againstWords: string | null;
  /** A tested-negative row also exists beside a positive association (`conflicts_with_tested_negative`). */
  alsoTestedNegative: boolean;
  /** Why a `supported` was not set (T688's release gate), verbatim. */
  withheld: string | null;
  /** The classical-secretion class that raised the association's level (T681's gate), as recorded; null when none did. */
  raisedBySecretion: string | null;
  independentSupports: number | null;
  correlatedCount: number;
  /** The gene's own Starship position (its cargo row), or null. */
  cargo: { element: string; family: string | null; words: string; assembly: string | null } | null;
  evidenceIds: string[];
  summary: string;
  method: string;
  ruleVersion: string;
}

export type GeneVirulenceView =
  /** The summary carries no block (a report written before T686, or a gene no annotator of the axis and no cargo row reached): nothing is drawn. */
  | { state: 'not_recorded'; inCell: false }
  | { state: 'block'; inCell: boolean; block: VirulenceBlockView };

/** `Starship element SSB000003.1 (Prometheus)`, or without the family when Starbase's comment gave none. */
export const starshipElementWords = (element: string, family: string | null): string => `Starship element ${element}${family === null ? '' : ` (${family})`}`;

/** A gene's virulence statement, as the cell, the drawer and the column decision read it. */
export function geneVirulence(gene: Pick<GeneSummaryView, 'virulenceRecord'>): GeneVirulenceView {
  const record = gene.virulenceRecord;
  if (record === null) return { state: 'not_recorded', inCell: false };
  const association = isVirulenceAssociation(record.association) ? record.association : null;
  const claims = association === 'supported' || association === 'candidate' || association === 'tested_negative';
  const track = record.hostTrack;
  const trackKnown = readHostContext(track ?? '');
  const effectorChip = record.effectorCandidate === true && (track === 'plant' || track === 'both');
  const reference = virulenceReferenceWords(record.referencePhenotype, record.referenceSpecies, record.referenceHostKingdom, record.referencePubmed);
  const level = association === 'supported' || association === 'candidate' ? record.associationLevel : null;
  const strong = association === 'supported' || (association === 'candidate' && isLevel(level) && VIRULENCE_CELL_LEVELS.includes(level));
  const block: VirulenceBlockView = {
    association,
    word: association !== null ? VIRULENCE_ASSOCIATION_WORDS[association] : record.association === null ? VIRULENCE_NOT_ASSESSED_WORDS : record.association,
    claims,
    strong,
    basisWords: strong ? (record.predictedRole ?? reference) : null,
    level: isLevel(level) ? level : null,
    levelWords: isLevel(level) ? levelWord(level) : null,
    kinds: record.evidenceKinds.map((key) => ({ key, word: VIRULENCE_KIND_WORDS[key as VirulenceEvidenceKind] ?? key })),
    hostTrack: track,
    hostTrackWords: track === null ? null : trackKnown === null ? track : HOST_CONTEXT_WORDS[trackKnown],
    effectorChip,
    predictedRole: record.predictedRole,
    referenceWords: reference,
    againstWords: association === 'tested_negative' ? (reference === null ? 'Evidence against: the reference is not recorded.' : `Evidence against: ${reference}`) : null,
    alsoTestedNegative: association !== 'tested_negative' && record.conflictsWithTestedNegative === true,
    withheld: record.associationWithheld,
    raisedBySecretion: record.levelRaisedBySecretion,
    independentSupports: record.independentSupports,
    correlatedCount: record.correlatedEvidenceIds.length,
    cargo: record.cargoElementId === null ? null : { element: record.cargoElementId, family: record.cargoElementFamily, words: starshipElementWords(record.cargoElementId, record.cargoElementFamily), assembly: record.cargoAssemblyAccession },
    evidenceIds: record.evidenceIds,
    summary: record.summary,
    method: record.method,
    ruleVersion: record.ruleVersion,
  };
  return { state: 'block', inCell: strong || effectorChip, block };
}

// --- the rows behind the block ------------------------------------------------------------------------------------

/** What a row of the axis says, read from its own qualifiers (`polarity` of a PHI-base hit or a classifier, `family_class` of a family): the words of the drawer's table. */
export const VIRULENCE_ROW_POLARITY_WORDS = {
  positive: 'Supports a virulence phenotype',
  negative: 'Evidence against: tested, no virulence phenotype',
  none: 'No claim (not a virulence phenotype)',
  notRecorded: 'No claim (polarity not recorded)',
  classifierPositive: 'Prediction: positive call',
  classifierNone: 'Prediction: not a positive call',
  effector_specific: 'Supports (effector-specific family)',
  virulence_associated: 'Supports (virulence-associated family)',
  context_only: 'Context only (no claim)',
  position: 'Position only',
} as const;

export interface VirulenceRowFacts {
  evidenceId: string;
  /** The row's evidence kind (`curated_reference`, `family`, `classifier`, `cargo_position`), or `other` for a feature type this build does not know. */
  kind: VirulenceEvidenceKind | 'other';
  kindWord: string;
  featureType: string;
  label: string | null;
  tool: string;
  toolVersion: string;
  /** The database and its release, as `PHIbase_release_v4.19`-style text. */
  database: string | null;
  levelHint: string;
  polarity: string | null;
  polarityWords: string;
  /** The row is evidence AGAINST an association (a tested negative): the drawer never omits it. */
  against: boolean;
  /** The claim's pathogen species, host species, phenotype and PubMed id as the row's qualifiers record them. */
  species: string | null;
  hostSpecies: string | null;
  phenotype: string | null;
  pubmed: string | null;
  referenceWords: string | null;
  /** The track the row was read on (`plant` or `animal`), when it records one. */
  track: string | null;
}

const qualifierOf = (row: EvidenceRowView, key: string): string | null => {
  const found = row.qualifiers.find((qualifier) => qualifier.key === key);
  return found === undefined || found.value === '' ? null : found.value;
};

/** A row of the axis (a `phi_hit`, `virulence_family`, classifier or cargo row) as the drawer's table shows it; `null` for a row of another feature type. */
export function virulenceRowFacts(row: EvidenceRowView): VirulenceRowFacts | null {
  const kind = VIRULENCE_FEATURE_KINDS[row.featureType];
  if (kind === undefined) return null;
  const polarity = qualifierOf(row, 'polarity');
  const familyClass = qualifierOf(row, 'family_class');
  const words = VIRULENCE_ROW_POLARITY_WORDS;
  let polarityWords: string;
  if (kind === 'curated_reference') polarityWords = polarity === 'positive' ? words.positive : polarity === 'negative' ? words.negative : polarity === 'none' ? words.none : words.notRecorded;
  else if (kind === 'family') polarityWords = familyClass === 'effector_specific' || familyClass === 'virulence_associated' || familyClass === 'context_only' ? words[familyClass] : words.notRecorded;
  else if (kind === 'classifier') polarityWords = polarity === 'positive' ? words.classifierPositive : polarity === 'none' ? words.classifierNone : words.notRecorded;
  else polarityWords = words.position;
  const species = qualifierOf(row, 'pathogen_species');
  const phenotype = qualifierOf(row, 'phenotype');
  const pubmed = qualifierOf(row, 'pubmed');
  const hostSpecies = qualifierOf(row, 'host_species');
  return {
    evidenceId: row.evidenceId,
    kind,
    kindWord: VIRULENCE_KIND_WORDS[kind],
    featureType: row.featureType,
    label: row.label,
    tool: row.tool,
    toolVersion: row.toolVersion,
    database: row.database,
    levelHint: row.levelHint,
    polarity,
    polarityWords,
    against: kind === 'curated_reference' && polarity === 'negative',
    species,
    hostSpecies,
    phenotype,
    pubmed,
    referenceWords: kind === 'curated_reference' ? virulenceReferenceWords(phenotype, species, qualifierOf(row, 'host_kingdom'), pubmed) : null,
    track: qualifierOf(row, 'track'),
  };
}

/** A gene's rows of the axis in the order the drawer lists them: the rows that support, the rows that are evidence against, then the rest; each group in the order the block lists them. */
export function virulenceRowsOf(rows: readonly EvidenceRowView[]): VirulenceRowFacts[] {
  const facts = rows.map(virulenceRowFacts).filter((fact): fact is VirulenceRowFacts => fact !== null);
  const rank = (fact: VirulenceRowFacts) => (fact.against ? 1 : fact.polarityWords.startsWith('Supports') || fact.polarity === 'positive' ? 0 : 2);
  return facts
    .map((fact, at) => ({ fact, at }))
    .sort((a, b) => rank(a.fact) - rank(b.fact) || a.at - b.at)
    .map(({ fact }) => fact);
}

// --- the BGC's Starship position ------------------------------------------------------------------------------------

export type StarshipCargoView =
  /** The summary carries no row (a genome input is not assessable, or the element does not overlap the BGC, or the report predates T686): nothing is drawn, and never "not cargo". */
  | { state: 'not_recorded' }
  | {
      state: 'cargo';
      element: string;
      family: string | null;
      /** `contained` or `partial`, or what the record says for a value this build does not know. */
      containment: string;
      /** `wholly within` or `partly overlapping, 42 %` (no number when the record gives none). */
      containmentWords: string;
      overlapFraction: number | null;
      assembly: string | null;
      /** `Lies within Starship element SSB000003.1 (Prometheus), wholly within.` */
      words: string;
    };

export const STARSHIP_CONTAINMENT_WORDS = { contained: 'wholly within', partial: 'partly overlapping' } as const;

function starshipCargoView(raw: unknown): StarshipCargoView {
  if (!isObject(raw)) return { state: 'not_recorded' };
  const element = text(raw.element);
  const containment = text(raw.containment);
  if (element === null || containment === null) return { state: 'not_recorded' };
  const family = text(raw.family);
  const fraction = count(raw.overlap_fraction);
  const containmentWords =
    containment === 'contained'
      ? STARSHIP_CONTAINMENT_WORDS.contained
      : containment === 'partial'
        ? fraction !== null && fraction >= 0 && fraction <= 1
          ? `${STARSHIP_CONTAINMENT_WORDS.partial}, ${Math.round(fraction * 100)} %`
          : STARSHIP_CONTAINMENT_WORDS.partial
        : containment;
  return {
    state: 'cargo',
    element,
    family,
    containment,
    containmentWords,
    overlapFraction: fraction,
    assembly: text(raw.assembly_accession),
    words: `Lies within ${starshipElementWords(element, family)}, ${containmentWords}.`,
  };
}

// --- the run's record of the axis ----------------------------------------------------------------------------------------

/** The counts of the run's axis that the step page names, in this order, with the words of a count (`10 candidate genes`). */
export const VIRULENCE_COUNT_WORDS: Readonly<Record<'supported' | 'candidate' | 'tested_negative', string>> = {
  supported: 'supported',
  candidate: 'candidate',
  tested_negative: 'tested negative',
};

export type VirulenceRunView =
  /** The dataset carries no record of the axis (a report written before T686, or an older server): nothing is drawn. */
  | { state: 'not_in_dataset' }
  | {
      state: 'recorded';
      /** At least one annotator of the axis finished in the run (`status` `assessed`). */
      assessed: boolean;
      /** The declared host context as recorded (`plant`, `animal`, `both`, `unknown`). */
      hostContext: string;
      /** The launcher's words for it, or the value as recorded when this build does not know it. */
      hostWords: string;
      /** The tooltip, a line each: the annotators that were not requested with the report's own reason, the closed release gate and the two-track statement. */
      titleLines: string[];
      /** The genes with a claim on the axis, in the order supported, candidate, tested negative; a count of 0 is left out. */
      counts: { key: 'supported' | 'candidate' | 'tested_negative'; word: string; genes: number }[];
      effectorCandidates: number;
    };

/**
 * The run's record of the virulence axis (`metadata.reconciliation.virulence` of the dataset: the server copies the report's own, without any gene). The declared host context is a value; the
 * annotators that were not requested are lines of the tooltip with the reasons the report records, unchanged; nothing is computed from the genes.
 */
export function virulenceRun(metadata?: unknown): VirulenceRunView {
  const reconciliation = isObject(metadata) ? metadata.reconciliation : undefined;
  const record = isObject(reconciliation) ? reconciliation.virulence : undefined;
  if (!isObject(record)) return { state: 'not_in_dataset' };
  const host = text(record.host_context);
  if (host === null) return { state: 'not_in_dataset' };
  const known = readHostContext(host);
  const titleLines: string[] = [];
  for (const entry of Array.isArray(record.not_run) ? record.not_run : []) {
    if (!isObject(entry) || entry.state !== 'not_requested') continue;
    const reasons = strings(entry.reasons);
    const annotator = text(entry.annotator);
    if (annotator !== null && reasons.length > 0) titleLines.push(`${annotator}: ${VIRULENCE_NOT_REQUESTED_LEAD}${reasons.join('; ')}`);
  }
  // an annotator that ran and left a part out (a PHI-base partition, the family track of the other host): one line for each part, named by the tool the report records, with its own reason
  for (const state of Object.values(isObject(record.annotators) ? record.annotators : {})) {
    if (!isObject(state) || state.state !== 'ran') continue;
    for (const part of Array.isArray(state.not_done) ? state.not_done : []) {
      const tool = isObject(part) && part.status === 'not_requested' ? text(part.tool) : null;
      const reason = isObject(part) ? text(part.reason) : null;
      if (tool !== null && reason !== null) titleLines.push(`${tool}: ${VIRULENCE_NOT_REQUESTED_LEAD}${reason}`);
    }
  }
  const gate = isObject(record.release_gate) ? record.release_gate : undefined;
  if (gate !== undefined && gate.open === false && text(gate.note) !== null) titleLines.push(text(gate.note) as string);
  titleLines.push(VIRULENCE_TWO_TRACK_WORDS);
  const byAssociation = isObject(record.by_association) ? record.by_association : {};
  const counts = (['supported', 'candidate', 'tested_negative'] as const)
    .map((key) => ({ key, word: VIRULENCE_COUNT_WORDS[key], genes: count(byAssociation[key]) ?? 0 }))
    .filter((entry) => entry.genes > 0);
  return {
    state: 'recorded',
    assessed: record.status === 'assessed',
    hostContext: host,
    hostWords: known === null ? host : HOST_CONTEXT_WORDS[known],
    titleLines,
    counts,
    effectorCandidates: count(record.effector_candidates) ?? 0,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The resistance track: self-resistance candidates of a cluster (T694's contract, read since T695; `docs/bgc_annotate.md` §6.2 P6 and §33.10, data dictionary §8.B4, §8.E23-E25, §8.O)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * Policy P6 (T694, board decisions 79 and 80) records a statement about the CLUSTER beside the role and never in its place: `BgcAnnotationSummary.resistance_candidates` (the genes that pass the
 * two-allele test, with their BUSCO marker, copy counts and distance to the boundary, and the documented target family where the curated panel matched), `GeneAnnotation.self_resistance` (the
 * gene's own block: a candidate, a co-located single-copy gene, a bacterial AMR profile) and the run's record `metadata.reconciliation.resistance`. This section is the ONE reader of the three
 * (`frontendGuidelines.test.mjs` fails a read of `.self_resistance`, `.resistance_candidates` or `.resistance` anywhere else): a view gets the views below, never the record.
 *
 * - THE WORDS of a row are fixed by the card (T695 item 3) and checked against it by `annotationRecord.test.mjs`. A candidate flags the cluster; it is not a function of the gene, and
 *   nothing here colours a gene, sets a role or says what a protein does. The OrthoDB description of a BUSCO marker is a description of the marker's GROUP, never printed as the gene's function.
 * - THE DOCUMENTED TARGET is shown only where the panel matched, as a configuration documented elsewhere (compound, species, the kind of evidence in the record's own words, the reference as
 *   a link), never as this cluster's mode of action (R3 is not computable); the record's own sentence (`documented_words`) and the panel's claim are the family block's tooltip.
 * - THE STANDING CLARIFICATION, "no resistance candidate" and "not assessable" are NOT sentences of the page (board decision 73; the user's decision 80 for this panel): they are the tooltip
 *   of the heading and of the run's value (a `title` with the same words in an `sr-only` description) and the About page. The page shows the candidates as data.
 * - NOT ASSESSABLE IS NOT NEGATIVE: a Gene Prediction single sequence whose clusters hold a marker copy holds no second allele, so the test is undefined for it (T698: one whose clusters hold
 *   none is assessed). The run's value says "not assessable", never `0`.
 * - THE PHRASES THE CARD FORBIDS (T695 item 4: its four, and the name of a gene for a Resfams hit, which is a resemblance to a bacterial profile) are written nowhere: not in this section, not in a
 *   component and not in a record the web holds. `annotationRecord.test.mjs` scans every string of every view over the records and `frontendGuidelines.test.mjs` every source file of the web.
 */

/** The standing clarification, a tested string (T695 item 2): the heading's tooltip and the About page, never a sentence of the page. */
export const RESISTANCE_CLARIFICATION =
  "Self-resistance candidates concern a cluster's own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance.";

/** The heading of the section (and of the step page's value). */
export const RESISTANCE_HEADING = 'Resistance candidates';

/** An assessed cluster with no candidate (a tooltip, never the page): the card's words. */
export const RESISTANCE_NO_CANDIDATE_WORDS = 'No resistance candidate';

/** The reasons a test can be not assessable, in a few words (the code is the producer's; a code this build does not know is printed as recorded, its underscores read as spaces). */
const RESISTANCE_NOT_ASSESSABLE_CODES: Readonly<Record<string, string>> = { single_sequence_input: 'single-sequence input' };

/** `Not assessable — single-sequence input`, from the recorded code. */
export const notAssessableWords = (code: string | null): string =>
  code === null ? 'Not assessable' : `Not assessable — ${RESISTANCE_NOT_ASSESSABLE_CODES[code] ?? code.split('_').join(' ')}`;

/** The card's wording table (T695 item 3): what the page says for each row of the track. */
export const RESISTANCE_ROW_WORDS = {
  self_resistance_candidate: 'Duplicated conserved gene in this cluster (self-resistance candidate)',
  bgc_colocation: 'Conserved single-copy gene in this cluster',
} as const;
export const amrProfileWords = (profile: string): string => `Matches bacterial AMR profile ${profile} (Resfams; bacterial model set)`;
export const targetFamilyWords = (compound: string, species: string): string => `Configuration documented for ${compound} in ${species}`;

/** The genus and species of an organism string (UniProt's carries the strain), as `binomial` of `self_resistance_panel.py` does: the first two words. */
export const speciesBinomial = (species: string): string => species.split(/\s+/).filter((word) => word !== '').slice(0, 2).join(' ');

/** What a family of the panel is not: the tooltip of its block holds the record's own sentence and the panel's claim, so a reader of the block is never told it is this cluster's mode of action. */
export const RESISTANCE_TARGET_BLOCK_LABEL = 'Documented target family';

export type ResistancePanelStatus = 'matched' | 'no_match' | 'not_read';
const isPanelStatus = (value: unknown): value is ResistancePanelStatus => value === 'matched' || value === 'no_match' || value === 'not_read';

export interface ResistanceReferenceView {
  doi: string;
  pmid: string;
  /** `Liu 2021` */
  label: string;
  doiUrl: string;
  pubmedUrl: string;
}

export interface ResistanceCaseView {
  /** `Configuration documented for restricticin in Aspergillus nomiae`: the card's words over the case's compound and the species' genus and species. */
  words: string;
  compound: string;
  species: string;
  /** The record's own words for the kind of evidence (`resistance shown experimentally`, `inferred from the cluster's content, not tested`). */
  evidenceWords: string;
  evidenceType: string;
  references: ResistanceReferenceView[];
}

export interface ResistanceFamilyView {
  family: string;
  enzyme: string;
  ec: string[];
  cases: ResistanceCaseView[];
  /** The record's own sentence for the family: a configuration documented elsewhere, never this cluster's mode of action (a tooltip). */
  documentedWords: string;
}

export interface ResistanceTargetView {
  families: ResistanceFamilyView[];
  /** The panel's constant sentence (a tooltip). */
  claim: string;
  panelVersion: string;
}

export interface ResistanceCandidateView {
  locusTag: string;
  evidenceId: string;
  buscoModel: string;
  buscoDataset: string | null;
  level: EvidenceLevel | null;
  levelWords: string | null;
  copiesTotal: number;
  copiesInBgc: number;
  copiesOutside: number;
  outsideLocusTags: string[];
  /** `2 copies in the assembly: 1 in this cluster, 1 outside every BGC` */
  copiesWords: string;
  distanceBp: number | null;
  boundarySide: string | null;
  genesFromBoundary: number | null;
  /** `20,020 bp from the nearer boundary (end); 7 genes between`; `null` when the record gives no distance. */
  distanceWords: string | null;
  inCoreExtent: boolean | null;
  /** `Inside the core extent` / `Outside the core extent`; `null` when the record does not say. */
  coreWords: string | null;
  panelStatus: ResistancePanelStatus | null;
  /** The documented target family, only where the panel matched. */
  target: ResistanceTargetView | null;
  /** The card's words for the row. */
  statement: string;
}

export type ResistanceBlockView =
  /** The summary carries no block (a report written before T694, or `self_resistance` did not run or failed): nothing is drawn, and never "no candidate". */
  | { state: 'not_recorded' }
  /** The test is undefined for the input (T689 D5): nothing is drawn on the cluster's card; the words are a tooltip. */
  | { state: 'not_assessable'; code: string | null; words: string; reason: string | null; titleLines: string[] }
  | {
      state: 'assessed';
      candidates: ResistanceCandidateView[];
      /** The conserved single-copy genes of the cluster with no second allele: recorded, never a candidate. */
      colocated: number;
      /** The tooltip of the heading: the standing clarification, and for a cluster with none, "No resistance candidate". */
      titleLines: string[];
    };

function referenceView(raw: unknown): ResistanceReferenceView | null {
  if (!isObject(raw)) return null;
  const doi = text(raw.doi);
  const pmid = text(raw.pmid);
  if (doi === null || pmid === null) return null;
  const author = text(raw.first_author);
  const year = count(raw.year);
  return {
    doi,
    pmid,
    label: [author, year === null ? null : String(year)].filter((part): part is string => part !== null).join(' ') || `DOI ${doi}`,
    doiUrl: `https://doi.org/${doi.split('/').map(encodeURIComponent).join('/')}`,
    pubmedUrl: `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(pmid)}/`,
  };
}

function targetView(raw: unknown): ResistanceTargetView | null {
  if (!isObject(raw)) return null;
  const families: ResistanceFamilyView[] = (Array.isArray(raw.families) ? raw.families : []).filter(isObject).flatMap((family) => {
    const name = text(family.family);
    if (name === null) return [];
    const cases: ResistanceCaseView[] = (Array.isArray(family.documented_cases) ? family.documented_cases : []).filter(isObject).flatMap((entry) => {
      const compound = text(entry.compound);
      const species = text(entry.species);
      if (compound === null || species === null) return [];
      return [
        {
          words: targetFamilyWords(compound, speciesBinomial(species)),
          compound,
          species,
          evidenceWords: text(entry.evidence_words) ?? '',
          evidenceType: text(entry.evidence_type) ?? '',
          references: (Array.isArray(entry.references) ? entry.references : []).map(referenceView).filter((ref): ref is ResistanceReferenceView => ref !== null),
        },
      ];
    });
    return [{ family: name, enzyme: text(family.enzyme) ?? '', ec: strings(family.ec), cases, documentedWords: text(family.documented_words) ?? '' }];
  });
  if (families.length === 0) return null;
  const claim = text(raw.claim) ?? '';
  return {
    families,
    claim,
    panelVersion: text(raw.panel_version) ?? '',
  };
}

const plural = (n: number, one: string, many: string): string => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;

function candidateView(raw: Record<string, unknown>): ResistanceCandidateView | null {
  const locusTag = text(raw.locus_tag);
  const marker = text(raw.busco_model);
  const total = count(raw.copies_total);
  const inBgc = count(raw.copies_in_bgc);
  const outside = count(raw.copies_outside_bgc);
  if (locusTag === null || marker === null || total === null || inBgc === null || outside === null) return null;
  const level = isLevel(raw.level) ? raw.level : null;
  const distance = count(raw.nearest_boundary_distance);
  const side = text(raw.boundary_side);
  const between = count(raw.genes_from_boundary);
  const core = typeof raw.in_core_extent === 'boolean' ? raw.in_core_extent : null;
  const panel = isPanelStatus(raw.target_panel_status) ? raw.target_panel_status : null;
  const target = panel === 'matched' ? targetView(raw.predicted_target) : null;
  return {
    locusTag,
    evidenceId: text(raw.evidence_id) ?? '',
    buscoModel: marker,
    buscoDataset: text(raw.busco_dataset),
    level,
    levelWords: level === null ? null : levelWord(level),
    copiesTotal: total,
    copiesInBgc: inBgc,
    copiesOutside: outside,
    outsideLocusTags: strings(raw.outside_copy_locus_tags),
    copiesWords: `${plural(total, 'copy', 'copies')} in the assembly: ${inBgc.toLocaleString('en-US')} in this cluster, ${outside.toLocaleString('en-US')} outside every BGC`,
    distanceBp: distance,
    boundarySide: side,
    genesFromBoundary: between,
    distanceWords:
      distance === null
        ? null
        : `${distance.toLocaleString('en-US')} bp from the nearer boundary${side === null ? '' : ` (${side})`}${between === null ? '' : `; ${plural(between, 'gene', 'genes')} between`}`,
    inCoreExtent: core,
    coreWords: core === null ? null : core ? 'Inside the core extent' : 'Outside the core extent',
    panelStatus: panel,
    target,
    statement: RESISTANCE_ROW_WORDS.self_resistance_candidate,
  };
}

/** The cluster's resistance-candidate block (`BgcAnnotationSummary.resistance_candidates`) as the card reads it. */
function resistanceBlockView(raw: unknown): ResistanceBlockView {
  if (!isObject(raw)) return { state: 'not_recorded' };
  if (raw.status === 'not_assessable') {
    const code = text(raw.not_assessable_reason);
    const reason = text(raw.reason);
    const words = notAssessableWords(code);
    return { state: 'not_assessable', code, words, reason, titleLines: [words, ...(reason === null ? [] : [reason]), RESISTANCE_CLARIFICATION] };
  }
  if (raw.status !== 'assessed') return { state: 'not_recorded' };
  const candidates = (Array.isArray(raw.candidates) ? raw.candidates : []).filter(isObject).map(candidateView).filter((entry): entry is ResistanceCandidateView => entry !== null);
  return {
    state: 'assessed',
    candidates,
    colocated: count(raw.colocated_gene_count) ?? 0,
    titleLines: [...(candidates.length === 0 ? [RESISTANCE_NO_CANDIDATE_WORDS] : []), RESISTANCE_CLARIFICATION],
  };
}

// --- a gene's block -------------------------------------------------------------------------------------------------

/** A gene's `self_resistance` block as the summary records it, field for field (a view words it; `geneSelfResistance`). */
export interface SelfResistanceRecord {
  candidate: boolean | null;
  buscoModel: string | null;
  copiesTotal: number | null;
  copiesOutside: number | null;
  nearestBoundaryDistance: number | null;
  /** The gene's place relative to the BGC's core extent, as the block records it; `null`: not recorded (never "outside"). */
  inCoreExtent: boolean | null;
  targetFamily: string | null;
  targetPanelStatus: string | null;
  notAssessableReason: string | null;
  bacterialAmrProfile: string | null;
  evidenceIds: string[];
  summary: string;
  ruleVersion: string;
  method: string;
}

function selfResistanceRecord(raw: unknown): SelfResistanceRecord | null {
  if (!isObject(raw)) return null;
  return {
    candidate: typeof raw.candidate === 'boolean' ? raw.candidate : null,
    buscoModel: text(raw.busco_model),
    copiesTotal: count(raw.copies_total),
    copiesOutside: count(raw.copies_outside_bgc),
    nearestBoundaryDistance: count(raw.nearest_boundary_distance),
    inCoreExtent: typeof raw.in_core_extent === 'boolean' ? raw.in_core_extent : null,
    targetFamily: text(raw.target_family),
    targetPanelStatus: text(raw.target_panel_status),
    notAssessableReason: text(raw.not_assessable_reason),
    bacterialAmrProfile: text(raw.bacterial_amr_profile),
    evidenceIds: strings(raw.evidence_ids),
    summary: text(raw.summary) ?? '',
    ruleVersion: text(raw.rule_version) ?? '',
    method: text(raw.method) ?? '',
  };
}

/** The candidate of the gene's cluster that has this locus tag, from the summary of the cluster (the gene's own block does not carry the compound or the species). */
function clusterCandidateOf(bgcRaw: Record<string, unknown>, locusTag: string): ResistanceCandidateView | null {
  const block = resistanceBlockView(bgcRaw.resistance_candidates);
  return block.state === 'assessed' ? (block.candidates.find((candidate) => candidate.locusTag === locusTag) ?? null) : null;
}

export type ResistanceStatementKey = 'self_resistance_candidate' | 'bgc_colocation' | 'bacterial_amr_model_hit' | 'target_family';

export interface ResistanceStatement {
  key: ResistanceStatementKey;
  /** The card's words. */
  words: string;
}

export type GeneSelfResistanceView =
  /** The summary carries no block (a report written before T694, or a gene no row of the track reached): nothing is drawn. */
  | { state: 'not_recorded'; inCell: false; inDrawer: false }
  | {
      state: 'block';
      /** The table cell writes something: a candidate or a bacterial AMR profile. A co-location and a test that is not assessable are the drawer's, not a claim. */
      inCell: boolean;
      /** The drawer has a term: the gene has an R2 row (a candidate or a co-location) or an AMR profile. A gene whose only block is "not assessable" (the whole run's state) has none. */
      inDrawer: boolean;
      statements: ResistanceStatement[];
      candidate: boolean | null;
      buscoModel: string | null;
      /** The cluster's view of this gene as a candidate (copy counts, distance, documented target), or null. */
      clusterCandidate: ResistanceCandidateView | null;
      copiesWords: string | null;
      distanceWords: string | null;
      /** `Inside the core extent` / `Outside the core extent`; `null` when the record does not say. A gene outside the core is the same candidate at the same level. */
      coreWords: string | null;
      targetFamily: string | null;
      amrProfile: string | null;
      notAssessable: string | null;
      evidenceIds: string[];
      summary: string;
      method: string;
      ruleVersion: string;
    };

/** A gene's resistance-track statement, as the cell, the drawer and the column decision read it. */
export function geneSelfResistance(gene: Pick<GeneSummaryView, 'selfResistanceRecord' | 'clusterCandidate'>): GeneSelfResistanceView {
  const record = gene.selfResistanceRecord;
  if (record === null) return { state: 'not_recorded', inCell: false, inDrawer: false };
  const candidate = gene.clusterCandidate;
  const statements: ResistanceStatement[] = [];
  if (record.candidate === true) statements.push({ key: 'self_resistance_candidate', words: RESISTANCE_ROW_WORDS.self_resistance_candidate });
  if (record.candidate === false) statements.push({ key: 'bgc_colocation', words: RESISTANCE_ROW_WORDS.bgc_colocation });
  if (record.bacterialAmrProfile !== null) statements.push({ key: 'bacterial_amr_model_hit', words: amrProfileWords(record.bacterialAmrProfile) });
  if (record.targetFamily !== null && record.targetPanelStatus === 'matched') {
    // the gene's `target_family` names the first family of the panel its protein belongs to; its configurations are the cluster's candidate record's (the gene's block holds the name only)
    for (const family of (candidate?.target?.families ?? []).filter((entry) => entry.family === record.targetFamily)) {
      for (const entry of family.cases) statements.push({ key: 'target_family', words: entry.words });
    }
  }
  const copiesWords =
    record.copiesTotal === null || record.copiesOutside === null
      ? null
      : `${plural(record.copiesTotal, 'copy', 'copies')} in the assembly, ${record.copiesOutside.toLocaleString('en-US')} outside every BGC`;
  const distanceWords = candidate?.distanceWords ?? (record.nearestBoundaryDistance === null ? null : `${record.nearestBoundaryDistance.toLocaleString('en-US')} bp from the nearer boundary`);
  return {
    state: 'block',
    inCell: record.candidate === true || record.bacterialAmrProfile !== null,
    inDrawer: record.candidate !== null || record.bacterialAmrProfile !== null,
    statements,
    candidate: record.candidate,
    buscoModel: record.buscoModel,
    clusterCandidate: candidate,
    copiesWords,
    distanceWords,
    coreWords: candidate?.coreWords ?? (record.inCoreExtent === null ? null : record.inCoreExtent ? 'Inside the core extent' : 'Outside the core extent'),
    targetFamily: record.targetFamily,
    amrProfile: record.bacterialAmrProfile,
    notAssessable: record.notAssessableReason === null ? null : notAssessableWords(record.notAssessableReason),
    evidenceIds: record.evidenceIds,
    summary: record.summary,
    method: record.method,
    ruleVersion: record.ruleVersion,
  };
}

// --- the release gate (T696) ------------------------------------------------------------------------------------------

/**
 * The release gate of the resistance track (T696, board decision 79; `policies.P6.release_gate`, written by reconciliation into `metadata.reconciliation.resistance.release_gate`): the BGC-level
 * resistance-candidate block is surfaced as a PRIORITISATION SIGNAL (the cluster's Resistance candidates, the step page's value and the overview column) only while the gate is `open`: measurements 1, 2 and 3
 * are recorded AND the error rate of measurement 1 has been approved. A dataset that records no gate (a report written before T696) is `not_recorded` and does not surface it: it could not have been calibrated.
 * The genes' own cells and drawer rows are evidence rows and are not behind the gate; no role, level or class depends on it.
 */
export type ResistanceGateView = { state: 'open' | 'closed' | 'not_recorded'; surfaced: boolean; missing: string[]; awaiting: string[] };

export function resistanceGate(metadata?: unknown): ResistanceGateView {
  const reconciliation = isObject(metadata) ? metadata.reconciliation : undefined;
  const record = isObject(reconciliation) ? reconciliation.resistance : undefined;
  const gate = isObject(record) ? record.release_gate : undefined;
  if (!isObject(gate) || (gate.state !== 'open' && gate.state !== 'closed')) return { state: 'not_recorded', surfaced: false, missing: [], awaiting: [] };
  const strings = (value: unknown): string[] => (Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []);
  // both fields must say open: one that says closed wins, so a half-edited record never surfaces the block
  const surfaced = gate.state === 'open' && gate.surfaced_as_prioritisation === true;
  return { state: surfaced ? 'open' : 'closed', surfaced, missing: strings(gate.missing_measurements), awaiting: strings(gate.awaiting) };
}

// --- the run's record -----------------------------------------------------------------------------------------------

export type ResistanceRunView =
  /** The dataset carries no record of the track (a report written before T694, or an older server): nothing is drawn. */
  | { state: 'not_in_dataset' }
  | {
      state: 'recorded';
      /** `assessed`, `not_assessable` (the test is undefined for the input) or `not_recorded` (the annotator did not run or failed: its failure is the annotator line's). */
      status: 'assessed' | 'not_assessable' | 'not_recorded';
      /** The value the step page shows: `17 candidate genes in 14 clusters`, `0`, or `not assessable`; `null` for `not_recorded`. */
      valueWords: string | null;
      candidateGenes: number;
      clusters: number;
      /** The tooltip, a line each: the state in the card's words, the recorded reason, the panel's reading and the standing clarification. */
      titleLines: string[];
      /** T696: the release gate is open, so the value is a prioritisation signal the page may show; closed (or not recorded), the page draws nothing of it. */
      surfaced: boolean;
    };

/**
 * The run's record of the track (`metadata.reconciliation.resistance` of the dataset: the server copies the report's own, without any gene). The value is the number of candidates (or "not assessable"
 * when the test is undefined for the input: never `0`); the explanation of an empty or undefined result is the tooltip and the About page (decision 80).
 */
export function resistanceRun(metadata?: unknown): ResistanceRunView {
  const reconciliation = isObject(metadata) ? metadata.reconciliation : undefined;
  const record = isObject(reconciliation) ? reconciliation.resistance : undefined;
  if (!isObject(record)) return { state: 'not_in_dataset' };
  const status = record.status;
  const surfaced = resistanceGate(metadata).surfaced;
  const genes = count(record.candidate_genes) ?? 0;
  const clusters = count(record.bgcs_with_candidates) ?? 0;
  if (status === 'not_assessable') {
    const code = text(record.not_assessable_reason);
    const reason = text(record.reason);
    return {
      state: 'recorded',
      status,
      valueWords: 'not assessable',
      candidateGenes: 0,
      clusters: 0,
      titleLines: [notAssessableWords(code), ...(reason === null ? [] : [reason]), RESISTANCE_CLARIFICATION],
      surfaced,
    };
  }
  if (status !== 'assessed') return { state: 'recorded', status: 'not_recorded', valueWords: null, candidateGenes: genes, clusters, titleLines: [], surfaced };
  const withBlock = count(record.bgcs_with_block);
  const byPanel = isObject(record.candidates_by_target_panel_status) ? record.candidates_by_target_panel_status : {};
  const notRead = count(byPanel.not_read) ?? 0;
  const titleLines: string[] = [];
  if (genes === 0) titleLines.push(RESISTANCE_NO_CANDIDATE_WORDS);
  else if (withBlock !== null && withBlock > clusters) titleLines.push(`${RESISTANCE_NO_CANDIDATE_WORDS}: ${(withBlock - clusters).toLocaleString('en-US')} of ${withBlock.toLocaleString('en-US')} clusters`);
  if (notRead > 0) titleLines.push(`Curated target panel not read for ${plural(notRead, 'candidate', 'candidates')}: InterProScan's rows were not available, which is not a finding of no match`);
  titleLines.push(RESISTANCE_CLARIFICATION);
  return {
    state: 'recorded',
    status,
    valueWords: genes === 0 ? '0' : `${plural(genes, 'candidate gene', 'candidate genes')} in ${plural(clusters, 'cluster', 'clusters')}`,
    candidateGenes: genes,
    clusters,
    titleLines,
    surfaced,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// Where a secreted protein would go once it is INSIDE A PLANT CELL (T831, the LOCALIZER annotator `host_localization`)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * LOCALIZER predicts where a SECRETED FUNGAL protein would go once it has entered a PLANT cell. **It is not the fungal cell's localization**, which is `localization_top` /
 * `localization_set` / `secretion_class` (T481, read by `geneLocalization` and `geneSecretion` above): fungi have no chloroplast, so a chloroplast call here is never a statement about the
 * fungus that secretes the protein. Every word this module writes says "in the plant cell" or names the compartment as the plant's, so the two readings can never be confused.
 *
 * The states of the data, told apart and never read as one another:
 * - `not_recorded`: the summary carries no block. A dataset written before the card, or a run in which the annotator did not run (the host gate: the run declared no plant host). NOT "none".
 * - `assessed` with no call: LOCALIZER was asked and called no compartment. A RESULT.
 * - `not_assessed`: it was not asked, and `reason` is the producer's words for why (no signal peptide of SignalP 6 or TargetP 2.0, an ambiguous residue).
 *
 * The probability and the window are the transit-peptide classifier's: the NUCLEUS has neither (LOCALIZER prints no probability for an NLS and names its motifs instead), so its probability
 * is `null` and is never shown as `0`. It sets no role and no level, and no policy reads it.
 */

/** The compartments of the HOST PLANT cell, each named as the plant's so no reader takes it for the fungal cell's (a `mitochondrion` here is the plant's). */
export const HOST_COMPARTMENT_WORDS = {
  chloroplast: 'Plant chloroplast',
  mitochondrion: 'Plant mitochondrion',
  nucleus: 'Plant nucleus',
} as const;

export const HOST_COMPARTMENTS: readonly string[] = ['chloroplast', 'mitochondrion', 'nucleus'];
const isCompartment = (value: unknown): value is keyof typeof HOST_COMPARTMENT_WORDS =>
  value === 'chloroplast' || value === 'mitochondrion' || value === 'nucleus';

/** A compartment in words; one this build does not know is printed as recorded, its underscores read as spaces. */
export const hostCompartmentWords = (compartment: string): string =>
  isCompartment(compartment) ? HOST_COMPARTMENT_WORDS[compartment] : compartment.split('_').join(' ');

/**
 * The heading of the BGC-level section. The gene table's column and the drawer's term are the short words "In the plant cell", written in those components as `Virulence` and `Resistance` are,
 * with `HOST_LOCALIZATION_TITLE` as their tooltip: what a reader must not confuse it with is the tooltip's and the About page's, never a sentence of the page (board decision 73).
 */
export const HOST_LOCALIZATION_HEADING = 'Inside the plant cell';

/** What the column's and the heading's tooltip says (the long sentence; the page itself keeps the short labels, board decision 73). */
export const HOST_LOCALIZATION_TITLE =
  'Where LOCALIZER predicts a secreted protein would go once it is inside a plant cell (a transit peptide or a nuclear localization signal). It is not where the protein goes in the fungus that secretes it, and it sets no role and no level.';

/** The same point in one short sentence, beside a call: a reader of the block is never told it is the fungal cell's localization. */
export const HOST_LOCALIZATION_CLARIFICATION = 'Predicted for the protein inside a plant cell, not in the fungus that secretes it.';

/** LOCALIZER was asked and called no compartment: a RESULT, never "not assessed". */
export const HOST_LOCALIZATION_NO_CALL_WORDS = 'No plant-cell compartment called';
/** It was not asked (the reason follows, in the producer's words). */
export const HOST_LOCALIZATION_NOT_ASSESSED_WORDS = 'Not assessed';

/** One compartment LOCALIZER called, as a view: every number is the record's and the nucleus keeps its `null` probability (never `0`). */
export interface HostLocalizationCallView {
  compartment: string;
  /** `Plant chloroplast`. */
  word: string;
  /** The transit-peptide classifier's probability, or `null` for the nucleus, which LOCALIZER prints none for. */
  probability: number | null;
  /** `probability 0.999`, or `null` where the record holds none (never `probability 0`). */
  probabilityWords: string | null;
  /** The transit peptide's window, 1-based in the FULL protein (`62–130`); `null` for a nucleus call and where the record holds none. */
  windowWords: string | null;
  /** The same window where LOCALIZER read it, in the mature sequence (`41–109`); `null` where the record holds none. */
  matureWindowWords: string | null;
  /** The NLS motifs of a nucleus call, as recorded; `[]` for a transit peptide. */
  motifs: string[];
  evidenceId: string;
}

/** A gene's `host_localization` block as the summary records it, field for field (a view words it; `geneHostLocalization`). */
export interface HostLocalizationRecord {
  status: string;
  reason: string | null;
  compartments: string[];
  calls: HostLocalizationCallView[];
  signalPeptideEnd: number | null;
  signalPeptideSource: string | null;
  evidenceIds: string[];
  summary: string;
  ruleVersion: string;
  method: string;
}

function hostCallView(raw: unknown): HostLocalizationCallView | null {
  if (!isObject(raw)) return null;
  const compartment = text(raw.compartment);
  const evidenceId = text(raw.evidence_id);
  if (compartment === null || evidenceId === null) return null;
  const probability = count(raw.probability);
  const start = count(raw.start);
  const end = count(raw.end);
  const matureStart = count(raw.mature_start);
  const matureEnd = count(raw.mature_end);
  return {
    compartment,
    word: hostCompartmentWords(compartment),
    probability,
    // a nucleus call has no probability: the record holds null and nothing is written, never `probability 0`
    probabilityWords: probability === null ? null : `probability ${probability}`,
    windowWords: start === null || end === null ? null : `${start.toLocaleString('en-US')}–${end.toLocaleString('en-US')}`,
    matureWindowWords: matureStart === null || matureEnd === null ? null : `${matureStart.toLocaleString('en-US')}–${matureEnd.toLocaleString('en-US')}`,
    motifs: strings(raw.motifs),
    evidenceId,
  };
}

/** The block as recorded, or `null` for anything that is no block (a key that is absent or null, a value that is no object, a block with no status): "not recorded", never a state of its own. */
export function hostLocalizationRecord(raw: unknown): HostLocalizationRecord | null {
  if (!isObject(raw)) return null;
  const status = text(raw.status);
  if (status === null) return null;
  return {
    status,
    reason: text(raw.reason),
    compartments: strings(raw.compartments),
    calls: (Array.isArray(raw.calls) ? raw.calls : []).map(hostCallView).filter((call): call is HostLocalizationCallView => call !== null),
    signalPeptideEnd: count(raw.signal_peptide_end),
    signalPeptideSource: text(raw.signal_peptide_source),
    evidenceIds: strings(raw.evidence_ids),
    summary: text(raw.summary) ?? '',
    ruleVersion: text(raw.rule_version) ?? '',
    method: text(raw.method) ?? '',
  };
}

/** What a gene's block holds, in the three states of the data. `inCell` is true only for a call: the table shows a result, the drawer says what the block holds. */
export type GeneHostLocalizationView =
  /** The summary carries no block: nothing is drawn, and never "none" (the run's own record says whether the annotator ran). */
  | { state: 'not_recorded'; inCell: false; inDrawer: false }
  | {
      state: 'assessed';
      /** True only when LOCALIZER called a compartment: an assessed gene with none is a result the drawer words, not a cell. */
      inCell: boolean;
      inDrawer: true;
      calls: HostLocalizationCallView[];
      /** The compartments called, in the recorded order, as one string; `HOST_LOCALIZATION_NO_CALL_WORDS` where none was called. */
      words: string;
      /** Where the mature sequence was cut and which tool recorded the site; `null` where the record does not say. */
      signalPeptideWords: string | null;
      summary: string;
      evidenceIds: string[];
      ruleVersion: string;
      method: string;
    }
  | {
      state: 'not_assessed';
      inCell: false;
      inDrawer: true;
      /** `Not assessed`; the producer's reason is `reason`, printed after it. */
      words: string;
      reason: string | null;
      signalPeptideWords: string | null;
      summary: string;
      evidenceIds: string[];
      ruleVersion: string;
      method: string;
    };

const hostSignalWords = (record: HostLocalizationRecord): string | null => {
  if (record.signalPeptideEnd === null) return null;
  const site = `Mature sequence cut after residue ${record.signalPeptideEnd.toLocaleString('en-US')}`;
  return record.signalPeptideSource === null ? site : `${site} (${record.signalPeptideSource})`;
};

/** A gene's host-localization statement, as the cell, the drawer and the column decision read it. */
export function geneHostLocalization(gene: Pick<GeneSummaryView, 'hostLocalizationRecord'>): GeneHostLocalizationView {
  const record = gene.hostLocalizationRecord;
  if (record === null) return { state: 'not_recorded', inCell: false, inDrawer: false };
  const signalPeptideWords = hostSignalWords(record);
  if (record.status !== 'assessed') {
    return {
      state: 'not_assessed',
      inCell: false,
      inDrawer: true,
      words: HOST_LOCALIZATION_NOT_ASSESSED_WORDS,
      reason: record.reason,
      signalPeptideWords,
      summary: record.summary,
      evidenceIds: record.evidenceIds,
      ruleVersion: record.ruleVersion,
      method: record.method,
    };
  }
  return {
    state: 'assessed',
    inCell: record.calls.length > 0,
    inDrawer: true,
    calls: record.calls,
    words: record.calls.length === 0 ? HOST_LOCALIZATION_NO_CALL_WORDS : record.calls.map((call) => call.word).join(', '),
    signalPeptideWords,
    summary: record.summary,
    evidenceIds: record.evidenceIds,
    ruleVersion: record.ruleVersion,
    method: record.method,
  };
}

/** One gene of the cluster LOCALIZER called a compartment for, as the BGC-level section lists it. */
export interface HostLocalizationGeneView {
  locusTag: string;
  compartments: string[];
  /** `Plant chloroplast, Plant nucleus`. */
  words: string;
  /** The probabilities the record holds, each already in words; a compartment the record holds none for (the nucleus) has no entry. */
  probabilityWords: string[];
}

/** What LOCALIZER found among the genes of one cluster. */
export type BgcHostLocalizationView =
  /** The summary carries no block: nothing is drawn, never "nothing is targeted". */
  | { state: 'not_recorded' }
  | {
      state: 'recorded';
      /** True when some gene of the cluster was called: the section is drawn only then (an assessed cluster with none is a result the tooltip words). */
      hasCalls: boolean;
      assessed: number;
      notAssessed: number;
      /** The genes called per compartment, in the order chloroplast, mitochondrion, nucleus, then anything the record adds. */
      byCompartment: { compartment: string; word: string; genes: number }[];
      genes: HostLocalizationGeneView[];
      /** The producer's own sentence (the tooltip), with the standing clarification after it. */
      titleLines: string[];
      summary: string;
      ruleVersion: string;
      method: string;
    };

/** The cluster's `host_localization` block as the section reads it (a summary with none is `not_recorded`). */
export function bgcHostLocalization(bgc: { annotation?: unknown } | null | undefined): BgcHostLocalizationView {
  const annotation: unknown = bgc?.annotation;
  const raw = isObject(annotation) ? annotation.host_localization : undefined;
  if (!isObject(raw)) return { state: 'not_recorded' };
  const assessed = count(raw.genes_assessed);
  if (assessed === null) return { state: 'not_recorded' };
  const counts = isObject(raw.by_compartment) ? raw.by_compartment : {};
  const order = (compartment: string): number => (HOST_COMPARTMENTS.indexOf(compartment) === -1 ? HOST_COMPARTMENTS.length : HOST_COMPARTMENTS.indexOf(compartment));
  const byCompartment = Object.entries(counts)
    .flatMap(([compartment, value]) => {
      const genes = count(value);
      return genes === null || genes <= 0 ? [] : [{ compartment, word: hostCompartmentWords(compartment), genes }];
    })
    .sort((a, b) => order(a.compartment) - order(b.compartment) || a.compartment.localeCompare(b.compartment));
  const genes = (Array.isArray(raw.genes) ? raw.genes : []).flatMap((entry): HostLocalizationGeneView[] => {
    if (!isObject(entry)) return [];
    const locusTag = text(entry.locus_tag);
    if (locusTag === null) return [];
    const compartments = strings(entry.compartments);
    const probabilities: string[] = [];
    for (const [key, field] of [
      ['chloroplast', 'chloroplast_probability'],
      ['mitochondrion', 'mitochondrion_probability'],
    ] as const) {
      const value = count(entry[field]);
      // a compartment the record holds no probability for (and the nucleus, which LOCALIZER prints none for) has no entry: never `0`
      if (value !== null) probabilities.push(`${hostCompartmentWords(key)} ${value}`);
    }
    return [{ locusTag, compartments, words: compartments.map(hostCompartmentWords).join(', '), probabilityWords: probabilities }];
  });
  const summary = text(raw.summary) ?? '';
  return {
    state: 'recorded',
    hasCalls: genes.length > 0,
    assessed,
    notAssessed: count(raw.genes_not_assessed) ?? 0,
    byCompartment,
    genes,
    titleLines: [...(summary === '' ? [] : [summary]), HOST_LOCALIZATION_CLARIFICATION],
    summary,
    ruleVersion: text(raw.rule_version) ?? '',
    method: text(raw.method) ?? '',
  };
}

// --- the host context of the run, as the head of a dashboard says it (T813) -----------------------------------------------

/** The resistance track's release gate in words, for the host-context tooltip: nothing for an open gate and nothing for a dataset that records none (a gate not recorded is not a gate that is closed). */
export const RESISTANCE_GATE_CLOSED_WORDS = 'Resistance track: release gate closed';

function resistanceGateWords(gate: ResistanceGateView): string | null {
  if (gate.state !== 'closed') return null;
  const parts = [...(gate.missing.length > 0 ? [`measurements not recorded: ${gate.missing.join(', ')}`] : []), ...(gate.awaiting.length > 0 ? [`awaiting ${gate.awaiting.join('; ')}`] : [])];
  return parts.length === 0 ? RESISTANCE_GATE_CLOSED_WORDS : `${RESISTANCE_GATE_CLOSED_WORDS} (${parts.join('; ')})`;
}

export type HostContextLineView =
  /** The dataset carries no record of the virulence run (a report written before T686, or an older server): the head draws nothing, and never "not declared". */
  | { state: 'not_recorded' }
  | {
      state: 'recorded';
      /** The declared host context as recorded (`plant`, `animal`, `both`, `unknown`). */
      hostContext: string;
      /** The launcher's words for it (`Not declared (default)` for `unknown`), or the value as recorded when this build does not know it. */
      hostWords: string;
      /** The tooltip, a line each: every tool left out for want of a declared host with the reason the report records, the virulence release gate when it is not open, the resistance release gate when it is not open, and the statement of the two host tracks. */
      titleLines: string[];
    };

/**
 * The host context of the run for the head of a dashboard (T813, the user's answer of 2026-11-20 to the leftovers of the retired step pages: "do the item 2 tooltip"): the value the run declared, drawn
 * whenever the dataset records the virulence run, the undeclared default (`unknown`) included, because the tooltip is where the reasons are (EffectorP and FunVFPred are not requested under an
 * undeclared host, and the report says so). A dataset that records no run draws nothing. The words are the report's and the launcher's (`virulenceRun`, `HOST_CONTEXT_WORDS`); the resistance gate
 * is the report's own state (`resistanceGate`), said only while it is not open. The page keeps the value; the explanation is a tooltip and the About page (board decision 73).
 */
export function hostContextLine(metadata?: unknown): HostContextLineView {
  const run = virulenceRun(metadata);
  if (run.state !== 'recorded') return { state: 'not_recorded' };
  const gate = resistanceGateWords(resistanceGate(metadata));
  return {
    state: 'recorded',
    hostContext: run.hostContext,
    hostWords: run.hostWords,
    titleLines: [...run.titleLines.filter((line) => line !== VIRULENCE_TWO_TRACK_WORDS), ...(gate === null ? [] : [gate]), VIRULENCE_TWO_TRACK_WORDS],
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The gene table's columns: one that no gene has a value for is not drawn (T432)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * A column of the gene table: drawn, or left out because no gene has a value (`not_run`: no gene was searched by the annotator that fills it, or, with a
 * `tool`, the annotator ran and that tool did not; `not_recorded`: the report was written before the values existed; T505).
 */
export type GeneColumnState =
  | { shown: true }
  | { shown: false; why: 'not_run'; annotator: string; tool?: string }
  | { shown: false; why: 'not_recorded'; note: string }
  | { shown: false; why: 'no_value' };

export interface GeneColumnsView {
  proteinClass: GeneColumnState;
  integrity: GeneColumnState;
  localization: GeneColumnState;
  /** The classical-secretion class (T505): drawn when some gene of the cluster has one. */
  secretion: GeneColumnState;
  /** The virulence axis (T687): drawn when some gene of the cluster has a claim on it (a candidate, a supported or a tested negative association, or an effector candidate). */
  virulenceColumn: GeneColumnState;
  /** The resistance track (T695): drawn when some gene of the cluster is a self-resistance candidate or has a bacterial AMR profile. */
  resistanceColumn: GeneColumnState;
  /** Where a secreted protein would go inside a PLANT cell (T831): drawn when LOCALIZER called a compartment for some gene of the cluster. */
  hostLocalizationColumn: GeneColumnState;
}

/**
 * Which of the optional columns of the BGC tab's gene table have a value for some gene of the cluster. A column in which no gene has one is not
 * drawn (a column of "Not run" or of dashes is an empty component); the `why` is the annotator's recorded state, kept for a view that wants it (T629: the table
 * draws no note, a failed annotator is the tab's one line; the table has no Flags column, the flags are in the gene's drawer). The
 * genes counted are those the summary lists; a gene it does not list has no value in any column. `states` (the dataset's record of the run) tells a
 * report written before the secretion class from a run SignalP did not take part in.
 */
export function geneColumns(bgc: GeneScope, states: AnnotateStatesView = ANNOTATE_STATES_NOT_RECORDED_VIEW): GeneColumnsView {
  const views = (bgc.genes ?? []).map((gene) => geneAnnotation(gene, bgc)).flatMap((view) => (view.state === 'annotated' ? [view.gene] : []));
  const column = (has: (gene: GeneSummaryView) => boolean, notRun?: { annotator: string; every: (gene: GeneSummaryView) => boolean }): GeneColumnState => {
    if (views.some(has)) return { shown: true };
    if (notRun && views.length > 0 && views.every(notRun.every)) return { shown: false, why: 'not_run', annotator: notRun.annotator };
    return { shown: false, why: 'no_value' };
  };
  const secretions = views.map((gene) => geneSecretion(gene, states));
  let secretion: GeneColumnState;
  if (secretions.some((view) => view.state === 'value')) secretion = { shown: true };
  else if (secretions.length > 0 && secretions.every((view) => view.state === 'not_recorded')) {
    const first = secretions[0];
    secretion = { shown: false, why: 'not_recorded', note: first.state === 'not_recorded' ? first.note : '' };
  } else if (secretions.length > 0 && secretions.every((view) => view.state === 'not_run')) {
    const tools = secretions.map((view) => (view.state === 'not_run' ? view.tool : null));
    if (tools.every((tool) => tool === SECRETION_TOOL)) secretion = { shown: false, why: 'not_run', annotator: 'localization', tool: SECRETION_TOOL };
    else if (tools.every((tool) => tool === null)) secretion = { shown: false, why: 'not_run', annotator: 'localization' };
    else secretion = { shown: false, why: 'no_value' };
  } else secretion = { shown: false, why: 'no_value' };
  return {
    proteinClass: column((gene) => gene.classWord !== null),
    // T629: integrity is shown whenever a check assessed it (competent, degraded, truncated model); not assessed and not applicable are not a value to show
    integrity: column((gene) => gene.integrity.state === 'value' && gene.integrity.value.assessed === true, {
      annotator: 'catalytic_integrity',
      every: (gene) => gene.integrity.state === 'not_run',
    }),
    localization: column((gene) => gene.localization.state === 'value' || gene.tmCount.state === 'value', {
      annotator: 'localization',
      every: (gene) => gene.localization.state === 'not_run' && gene.tmCount.state === 'not_run',
    }),
    secretion,
    // T687: a gene whose block records no claim (`none`, not assessed, a Starship position alone) writes nothing in the cell; the drawer says what the block holds
    virulenceColumn: column((gene) => geneVirulence(gene).state === 'block' && geneVirulence(gene).inCell),
    // T695: a gene that is a candidate or has a bacterial AMR profile is a statement; a co-location and a test that is not assessable are the drawer's
    resistanceColumn: column((gene) => geneSelfResistance(gene).inCell),
    // T831: a gene LOCALIZER called a compartment of the plant cell for is a result; an assessed gene with no call and one it was not asked about are the drawer's
    hostLocalizationColumn: column((gene) => geneHostLocalization(gene).inCell, {
      annotator: 'host_localization',
      every: (gene) => gene.hostLocalizationRecord === null,
    }),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The words of a cell, a column or a note that has no summary or no value to show, from the recorded states (T432)
// ---------------------------------------------------------------------------------------------------------------------

/** Why the cluster's genes have no BGC Annotate role, in a few words (the track's legend): the recorded cause, or what the state itself says. */
export function annotationShortCause(states: AnnotateStatesView, state: 'not_in_dataset' | 'no_annotator'): string {
  if (state === 'no_annotator') return 'its run ran no annotator';
  if (states.state === 'not_recorded' && states.served) return 'the server found no BGC Annotate report for this sample';
  if (states.state === 'recorded') {
    if (states.reconciliation.state === 'failed') return 'its reconciliation failed, so the dataset holds no summary';
    if (states.notPlaced !== null) return 'its summaries were not placed in this dataset';
  }
  return 'the dataset holds no summary of this cluster';
}

/** The annotators a cluster's summary lists as not having searched it, split by their recorded state (the step table's Annotators cell). */
export interface NotRunSplit {
  failed: string[];
  notRequested: string[];
  /** The opt-in ones the run did not ask for: said once on the page, not in the cell. */
  optIn: string[];
  /** Annotators that ran on the sample and searched nothing of this cluster. */
  notSearched: string[];
  /** The ones the dataset records no state for: the cell says "Not run" and names no cause. */
  unlisted: string[];
}

export function splitNotRun(states: AnnotateStatesView, names: readonly string[]): NotRunSplit {
  const split: NotRunSplit = { failed: [], notRequested: [], optIn: [], notSearched: [], unlisted: [] };
  for (const name of names) {
    const entry = annotatorState(states, name);
    if (entry === null) split.unlisted.push(name);
    else if (entry.kind === 'failed') split.failed.push(name);
    else if (entry.kind === 'not_requested') (entry.optIn ? split.optIn : split.notRequested).push(name);
    else split.notSearched.push(name);
  }
  return split;
}

export const SUMMARY_LISTS_NO_GENE_CELL = 'No gene in the summary';


// ---------------------------------------------------------------------------------------------------------------------
// The genes no BGC lists: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept (T614)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The reserved key the server answers the rows behind these genes to (`bgc=outside-bgcs` of `GET /api/results/annotation-evidence`;
 * `consolidation/models.py` `OUTSIDE_BGCS_KEY`, which `annotationRecord.test.mjs` keeps equal). It is not an id a BGC can have.
 */
export const OUTSIDE_BGCS_ID = 'outside-bgcs';

/**
 * The genes no BGC lists, as a scope the gene table reads like a BGC: `genes` are the dataset's `genes_outside_bgcs` and `annotation` holds, as plain
 * JSON, what `geneAnnotation` and `geneColumns` read of it, `locus_tags` (the genes that carry a summary of their own) and `tools_run` (the annotators that
 * searched them, from those summaries: no gene is searched by an annotator its own summary does not list). Nothing is invented: a gene with no summary of
 * its own is not in `locus_tags`, and says so in the table.
 */
export interface OutsideGenesScope extends GeneScope {
  consolidated_id: typeof OUTSIDE_BGCS_ID;
  genes: readonly OutsideBgcGene[];
}

export type OutsideGenesView =
  | { state: 'not_applicable' }
  | { state: 'not_recorded'; note: string }
  | { state: 'none'; note: string }
  | { state: 'genes'; scope: OutsideGenesScope; count: number };

/** A Gene Prediction dataset whose BGC Mining report predates the record of the genes outside the BGCs: only the genes of the BGCs were annotated. */
export const OUTSIDE_GENES_NOT_RECORDED = `The BGC Mining report of this sample does not record the genes outside every BGC (it was written before they were recorded), so ${STEP} annotated only the genes of the BGCs. Run funsuite bgc-mining --from-gene-prediction on the sample again, then ${BGC_ANNOTATE_COMMAND}, to annotate every protein the Gene Prediction step kept.`;

/** Every gene Gene Prediction kept is in a BGC: nothing lies outside. */
export const OUTSIDE_GENES_NONE = `Every gene the Gene Prediction step kept is in a BGC, so ${STEP} annotated no gene outside one.`;

/**
 * The genes of the dataset's Gene Prediction sequence that no BGC lists (`genes_outside_bgcs`), as BGC Annotate's step page shows them. `not_applicable`: the dataset's input did not come from Gene Prediction and records no such genes (BGC Annotate
 * annotates the genes of the BGCs alone), so the page has nothing to say; `not_recorded`: a Gene Prediction dataset whose BGC Mining report predates the record
 * (never inferred from the BGCs' genes); `none`: every gene is in a BGC; `genes`: the scope the gene table reads.
 */
export function outsideBgcGenes(
  report: { genes_outside_bgcs?: readonly OutsideBgcGene[] | null },
  /** Whether the dataset's input came from Gene Prediction (`utils/genePrediction.ts` `readsStepZeroOutput`, the one reader of that record: asked by the caller). */
  fromGenePrediction: boolean,
): OutsideGenesView {
  const genes = report.genes_outside_bgcs;
  if (genes === undefined || genes === null) return fromGenePrediction ? { state: 'not_recorded', note: OUTSIDE_GENES_NOT_RECORDED } : { state: 'not_applicable' };
  if (genes.length === 0) return { state: 'none', note: OUTSIDE_GENES_NONE };
  const annotated = genes.filter((gene) => isObject(gene.annotation));
  const toolsRun = [...new Set(annotated.flatMap((gene) => strings((gene.annotation as unknown as Record<string, unknown>).tools_run)))].sort();
  const scope: OutsideGenesScope = {
    consolidated_id: OUTSIDE_BGCS_ID,
    genes,
    annotation: { bgc_id: OUTSIDE_BGCS_ID, locus_tags: annotated.map((gene) => gene.locus_tag), tools_run: toolsRun },
  };
  return { state: 'genes', scope, count: genes.length };
}

/** CoreFinder's label of a gene (`annotations.corefinder_function`), as recorded; null where CoreFinder labelled none (it did not run, or the gene is in no BGC). */
export function geneCorefinderLabel(gene: Pick<GeneFeature, 'annotations'>): string | null {
  return isObject(gene.annotations) ? text(gene.annotations.corefinder_function) : null;
}

// ---------------------------------------------------------------------------------------------------------------------
// Every gene Gene Prediction kept, in coordinate order (T640)
// ---------------------------------------------------------------------------------------------------------------------

/** Where a gene of a mixed table sits: the consolidated BGCs that list it (none outside every BGC) and the key its evidence rows are asked under. */
export interface GenePlacement {
  bgcIds(locusTag: string): readonly string[];
  /** `{ consolidated_id }` of the BGC (the gene's first) or of `OUTSIDE_BGCS_ID`: one stable object for each key, as the evidence hook compares by identity. */
  evidenceScope(locusTag: string): { consolidated_id: string };
}

/** The reserved id of the scope that holds every gene: a table key only, never a request key (the rows are asked under each gene's own BGC or `OUTSIDE_BGCS_ID`). */
export const ALL_GENES_ID = 'all-genes';

export interface AllGenesScope extends GeneScope {
  consolidated_id: typeof ALL_GENES_ID;
  genes: readonly GeneFeature[];
  placement: GenePlacement;
}

/** One gene of the Gene Prediction sequence and the consolidated BGCs that list it (`[]`: it lies in none). */
export interface StepZeroGene {
  gene: GeneFeature;
  scaffold: string;
  bgcIds: string[];
}

export type StepZeroGenesView =
  | { state: 'not_applicable' }
  | { state: 'not_recorded'; note: string }
  | {
      state: 'genes';
      /** Coordinate order. */
      genes: StepZeroGene[];
      scope: AllGenesScope;
      inBgcs: number;
      outside: number;
      /** Genes with a BGC Annotate summary of their own, and the locus tags of those with none. */
      annotated: number;
      withoutSummary: string[];
    };

/**
 * Every gene the Gene Prediction step kept, in coordinate order: the genes of the consolidated BGCs (a gene two BGCs list is one row with both ids) and the genes no BGC lists
 * (`outsideBgcGenes`), with each one's BGCs, as the BGC Annotate step page's "All genes" table and the BGC Mining page's sequence view read them. `not_applicable` and
 * `not_recorded` are `outsideBgcGenes`' own states: a dataset that predates the record of the genes outside the BGCs lists the genes of the BGCs alone and says so, never
 * inferred. Nothing is computed beyond the join: the annotation scope of the table is the union of the genes' own summaries (`tools_run`) and the genes that have one.
 */
export function stepZeroGenes(
  report: { bgcs?: readonly ConsolidatedBGC[] | null; genes_outside_bgcs?: readonly OutsideBgcGene[] | null },
  fromGenePrediction: boolean,
): StepZeroGenesView {
  const outside = outsideBgcGenes(report, fromGenePrediction);
  if (outside.state === 'not_applicable' || outside.state === 'not_recorded') return outside;
  const byTag = new Map<string, StepZeroGene>();
  for (const bgc of report.bgcs ?? []) {
    for (const gene of bgc.genes ?? []) {
      const known = byTag.get(gene.locus_tag);
      if (known === undefined) byTag.set(gene.locus_tag, { gene, scaffold: bgc.scaffold, bgcIds: [bgc.consolidated_id] });
      else if (!known.bgcIds.includes(bgc.consolidated_id)) known.bgcIds.push(bgc.consolidated_id);
    }
  }
  for (const gene of outside.state === 'genes' ? outside.scope.genes : []) {
    if (!byTag.has(gene.locus_tag)) byTag.set(gene.locus_tag, { gene, scaffold: gene.scaffold, bgcIds: [] });
  }
  const genes = [...byTag.values()].sort(
    (a, b) => a.scaffold.localeCompare(b.scaffold) || a.gene.start - b.gene.start || a.gene.end - b.gene.end || a.gene.locus_tag.localeCompare(b.gene.locus_tag),
  );
  const summarised = genes.filter((row) => isObject(row.gene.annotation));
  const toolsRun = [...new Set(summarised.flatMap((row) => strings((row.gene.annotation as unknown as Record<string, unknown>).tools_run)))].sort();
  const bgcIdsOf = new Map(genes.map((row) => [row.gene.locus_tag, row.bgcIds] as const));
  const scopes = new Map<string, { consolidated_id: string }>();
  const evidenceScope = (locusTag: string): { consolidated_id: string } => {
    const key = bgcIdsOf.get(locusTag)?.[0] ?? OUTSIDE_BGCS_ID;
    let scope = scopes.get(key);
    if (scope === undefined) {
      scope = { consolidated_id: key };
      scopes.set(key, scope);
    }
    return scope;
  };
  return {
    state: 'genes',
    genes,
    scope: {
      consolidated_id: ALL_GENES_ID,
      genes: genes.map((row) => row.gene),
      annotation: { bgc_id: ALL_GENES_ID, locus_tags: summarised.map((row) => row.gene.locus_tag), tools_run: toolsRun },
      placement: { bgcIds: (locusTag) => bgcIdsOf.get(locusTag) ?? [], evidenceScope },
    },
    inBgcs: genes.filter((row) => row.bgcIds.length > 0).length,
    outside: genes.filter((row) => row.bgcIds.length === 0).length,
    annotated: summarised.length,
    withoutSummary: genes.filter((row) => !isObject(row.gene.annotation)).map((row) => row.gene.locus_tag),
  };
}
