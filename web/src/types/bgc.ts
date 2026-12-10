/**
 * Strict TypeScript interfaces for FungiBGC Consolidated Database.
 * Perfectly mirrors the backend Pydantic schemas in funsuite_bgc_np.consolidation.models.
 */

export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export type JsonObject = Record<string, JsonValue | unknown>;

/**
 * Provenance label carried by records whose values may not come from an upstream tool.
 * Vocabulary (mirrors `MethodLabel` in the Pydantic models):
 *   - `upstream:<tool>@<version>` value produced by the named upstream tool/version
 *   - `funsuite-heuristic:<name>` value produced by a FunSuite-internal heuristic
 *   - `not_computed`             the producer ran but did not compute this value
 * `null`/absent means the producer did not declare provenance (outputs written before
 * this field existed).
 */
export type MethodLabel =
  | `upstream:${string}@${string}`
  | `funsuite-heuristic:${string}`
  | 'not_computed';

export interface ToolEvidence {
  tool_name: string;
  original_id: string;
  raw_class: string;
  start: number;
  end: number;
  score?: number | null;
  method?: MethodLabel | null;
  metadata?: JsonObject;
}

export interface DomainFeature {
  id?: string;
  name?: string;
  domain?: string;
  start?: number;
  end?: number;
  source?: string;
  score?: number;
}

/**
 * BGC Annotate (T263): the evidence row and the per-gene and per-BGC summaries (docs/bgc_annotate.md §2-§5,
 * docs/data_dictionary.md §8). The vocabulary is `src/funsuite_bgc_np/annotation_vocab.yaml`; the five unions below
 * are its lists (`dataIngestion.test.mjs` keeps them equal to the file and to models.py). BGC Annotate writes the
 * summaries in its own report (`bgc_annotate/bgc_annotate.json`) and the server's merge puts them on the genes and
 * BGCs of the dataset, every field present but a BGC's `context_rows` (T350): `annotation` is absent or null until BGC Annotate
 * has run on the sample. The evidence tables are not sent. A BGC's own BGC-level rows (`context_rows`) are in the report and not in the
 * dataset (`BgcAnnotationInDataset`); the page asks the server for one BGC's when it shows them (`BgcContextRowsResponse`), and for the rows behind its genes' summaries when a gene's evidence is opened (`BgcGeneEvidenceRowsResponse`, T352).
 */
export type EvidenceLevel = 'E1' | 'E2' | 'E3' | 'E4' | 'E5';

export type EvidenceClass =
  | 'sequence_model_match'
  | 'sequence_similarity'
  | 'orthology_transfer'
  | 'structural_similarity'
  | 'ml_prediction'
  | 'rule_based_inference'
  | 'imported_tool_output'
  | 'genomic_context';

export type AnnotationRole =
  | 'scaffold_biosynthesis'
  | 'tailoring'
  | 'precursor_biosynthesis'
  | 'activation_processing'
  | 'transport'
  | 'regulation'
  | 'resistance_immunity'
  | 'other_enzymatic'
  | 'signaling'
  | 'nonself_recognition'
  | 'meiotic_drive'
  | 'virulence'
  | 'stress_resistance'
  | 'dna_chromatin'
  | 'other_cellular'
  | 'starship_machinery'
  | 'te_derived'
  | 'housekeeping_likely'
  | 'unknown_conserved'
  | 'unknown';

/**
 * The verdict of the integrity check (spec §4.4). Since T820 `not_assessed` is a gene whose protein class is known and whose domains no rule covers, and
 * `not_applicable` a gene with no protein class and no domain a rule covers (no check applies); a report written before says `not_applicable` for a class
 * that is no enzyme family and `not_assessed` for every other gene without a verdict.
 */
export type IntegrityStatus = 'competent' | 'degraded' | 'truncated_model' | 'not_assessed' | 'not_applicable';

/** Which integrity check a verdict is of (T820, spec §4.4): `catalytic` (an enzyme) or `domain` (a protein that is no enzyme, or a Starship component's domain). */
export type IntegrityKind = 'catalytic' | 'domain';
/** Where a verdict of the integrity check comes from (T824, `IntegrityVerdictSource` of models.py); `pirsr` (InterProScan's PIRSR) is positive only. */
export type IntegrityVerdictSource = 'residue_rule' | 'antismash_asf' | 'starship_component' | 'pirsr';

export type AnnotationFlagName =
  | 'no_usable_translation'
  | 'housekeeping_candidate'
  | 'dirigent_like_candidate'
  | 'core_ml_only'
  | 'core_disagreement'
  | 'core_or_tailoring_ambiguous'
  | 'membership_support_weak'
  | 'tm_unchecked'
  | 'tf_without_dbd_check_gene_model'
  | 'possible_split_tf'
  | 'dbd_motif_noncanonical'
  | 'possible_fused_gene_model'
  | 'tm_topology_not_assessed'
  | 'transport_role_withheld'
  | 'e1_without_integrity_check'
  | 'e1_truncated_integrity'
  | 'e1_degraded_as_reference'
  | 'structure_te_like';

/**
 * The classical-secretion class of a gene (T481, `funsuite-heuristic:classical-secretion`, hint E4: it sets no role and no level),
 * its reasons and the GPI proxy's reading (`docs/bgc_annotate.md` §14.10). `classical`: a SignalP Sec/SPI signal peptide, no
 * transmembrane helix starting after it, no ER-retention signal and no GPI anchor, all assessed. `sp_retained`: a signal peptide and a
 * reason in `secretion_reasons`. `topology_not_assessed` / `gpi_not_assessed`: a signal peptide, no reason against and a part not
 * assessed. `targetp_only` (T681): SignalP found no signal peptide and TargetP 2.0 (the user's licensed copy, when chosen at setup) calls one; a
 * second opinion, never `classical`. `deeploc_extracellular_only`: no signal peptide, DeepLoc called Extracellular (reported apart, never merged).
 * `not_secreted`: neither. A gene with no class (`null`) is one SignalP was not run on, or a report written before the card.
 */
export type SecretionClass =
  | 'classical'
  | 'sp_retained'
  | 'topology_not_assessed'
  | 'gpi_not_assessed'
  | 'targetp_only'
  | 'deeploc_extracellular_only'
  | 'not_secreted';

/** Why a gene's secretion class is what it is. `targetp_disagrees_with_signalp` (T681): TargetP 2.0 and SignalP 6 differ on whether the protein has a signal peptide (the reason of `targetp_only`; also added, last, to a gene with a SignalP signal peptide that TargetP does not call SP). */
export type SecretionReason =
  | 'tm_helix_after_signal_peptide'
  | 'er_retention_signal'
  | 'gpi_anchor_proxy'
  | 'no_tm_source_run'
  | 'deeptmhmm2_no_full_length_topology'
  | 'deeploc_not_run'
  | 'gpi_proxy_not_used'
  | 'targetp_disagrees_with_signalp';

export type GpiProxyReading = 'positive' | 'negative';

/**
 * One feature an annotator found (spec §3.1, §3.2). A gene row has `locus_tag` and `seq_key` and no `bgc_id`; a BGC
 * row has `bgc_id` (and `bgc_ids` = `[bgc_id]`) and no `locus_tag` / `protein_id` / `seq_key`, and a position on it is
 * on the genome (`qualifiers.coord_system` `genome`). Positions are 1-based inclusive; a value not recorded is null.
 */
export interface AnnotationEvidence {
  bgc_id: string | null;
  locus_tag: string | null;
  protein_id: string | null;
  bgc_ids: string[];
  evidence_id: string;
  seq_key: string | null;
  annotator: string;
  tool: string;
  tool_version: string;
  db_name: string | null;
  db_version: string | null;
  method: MethodLabel;
  feature_type: string;
  feature_id: string;
  feature_label: string | null;
  q_start: number | null;
  q_end: number | null;
  score: number | null;
  score_kind: string | null;
  evalue: number | null;
  identity: number | null;
  q_coverage: number | null;
  t_coverage: number | null;
  evidence_class: EvidenceClass;
  level_hint: EvidenceLevel;
  qualifiers: JsonObject;
}

/** A flag reconciliation set on a gene (spec §4.5), with its reason and the rows it rests on. */
export interface AnnotationFlag {
  flag: AnnotationFlagName;
  reason: string | null;
  evidence_ids: string[];
}

/** Two sources that disagree, recorded by the policy (P1-P18) that met them, never resolved silently. */
export interface AnnotationConflict {
  policy: string;
  evidence_ids: string[];
  note: string;
}

/** The statuses of an EC vote (policy P17, T474): `accepted` is in `GeneAnnotation.ec`; `single_family` has fewer families than the minimum; `rejected` carries its reason. */
export type EcVoteStatus = 'accepted' | 'single_family' | 'rejected';

/** One evidence row behind an EC vote: the method family it votes for (`ORTH`, `REF`, `ML`, `FAM`), its annotator and evidence id, the EC it proposed after ENZYME's normalisation and a note. */
export interface EcVoteSource {
  family: string;
  annotator: string;
  evidence_id: string;
  ec: string;
  note: string | null;
}

/**
 * What the EC consensus (policy P17, T474) found for one EC of one gene: `GeneAnnotation.ec_votes`. `families` are the
 * independent method families that support `ec`; `enzyme_name` is ENZYME's name for it in the pinned release.
 */
export interface EcVote {
  ec: string;
  depth: number;
  families: string[];
  sources: EcVoteSource[];
  status: EcVoteStatus;
  reason: string | null;
  enzyme_name: string | null;
}

/**
 * The virulence axis of a gene (policy P19, T686, board decision 79; `docs/bgc_annotate.md` §32.11, `VirulenceAnnotation` of `models.py`): a recorded property BESIDE the role.
 * It changes no `protein_class`, `reaction_class`, `ec` or `level` of the gene; its one effect on the role is T826's `P19.role_move`: a `supported` association gives a gene whose role is one of the roles the policy lists the role `virulence`. `association`: `supported` (a row of the E1-E3 grade that is not a classifier,
 * and T688's release gate open), `candidate` (a classifier call, an E4 row, or a `supported` the gate withheld: `association_withheld` says so), `tested_negative`, `none` (assessed,
 * nothing) or `null` (not assessed: no virulence annotator ran, the block then holds the Starship cargo position alone). `association_level` is the level of the strongest positive row
 * (`null` unless supported or candidate). `effector_candidate` is plant-track only (`null` elsewhere). `cargo_*` is the gene's own Starship cargo row (T685): a position, never a virulence
 * claim. Absent (not recorded) in a dataset written before the card; `utils/annotationRecord.ts` is the one reader (`geneVirulence`, T687).
 */
export type VirulenceAssociation = 'supported' | 'candidate' | 'tested_negative' | 'none';
export type VirulenceEvidenceKind = 'curated_reference' | 'family' | 'classifier' | 'secretion' | 'cargo_position';
export type VirulenceHostTrack = 'plant' | 'animal' | 'both' | 'unknown';

export interface VirulenceAnnotation {
  association: VirulenceAssociation | null;
  association_level: EvidenceLevel | null;
  evidence_kinds: VirulenceEvidenceKind[];
  host_track: VirulenceHostTrack | null;
  effector_candidate: boolean | null;
  predicted_virulence_role: string | null;
  reference_phenotype: string | null;
  reference_species: string | null;
  reference_host_kingdom: string | null;
  reference_pubmed: string | null;
  conflicts_with_tested_negative: boolean | null;
  independent_supports: number | null;
  correlated_evidence_ids: string[];
  association_withheld: string | null;
  /** The secretion class that raised the association's level (T681's gate: an effector-specific family on a classically secreted gene is E2, not E3); the class gates strength, never existence. */
  level_raised_by_secretion: SecretionClass | null;
  cargo_element_id: string | null;
  cargo_element_family: string | null;
  cargo_assembly_accession: string | null;
  evidence_ids: string[];
  summary: string;
  rule_version: string;
  method: MethodLabel;
}

/**
 * The resistance track beside the role (policy P6, T694, board decisions 79 and 80; `docs/bgc_annotate.md` §33.10, `SelfResistanceAnnotation` and `BgcResistanceCandidates` of `models.py`). The rows of the
 * track (R1 `bacterial_amr_model_hit`, R2 `self_resistance_candidate`, the co-location `bgc_colocation`) flag a CLUSTER: `resistance_immunity` comes from a confirmed E1 reference whose own role is resistance or, since T826 (`P6.candidate_role`), from a candidate (R2)
 * whose `target_panel_status` is `matched`; no other row of the track gives a role. Both blocks are absent (not recorded) in a dataset written before the card, never inferred; `utils/annotationRecord.ts` is the one reader (T695 builds the view).
 */
export type ResistanceStatus = 'assessed' | 'not_assessable';
/** What the curated target panel (T693) said of a candidate's protein: `matched`, `no_match` (InterProScan's rows were read and it is in no listed family) or `not_read` (NOT a finding of no match). */
export type TargetPanelStatus = 'matched' | 'no_match' | 'not_read';
export type TargetEvidenceType = 'experimental_self_resistance' | 'inferred_from_cluster_content' | 'target_only';

/** A reference of a documented configuration (T693). */
export interface PanelReference {
  doi: string;
  pmid: string;
  first_author: string;
  year: number;
}

export interface PanelCase {
  compound: string;
  species: string;
  gene: string | null;
  evidence_type: TargetEvidenceType;
  evidence_words: string;
  references: PanelReference[];
  housekeeping_accession?: string | null;
}

export interface PanelBasis {
  accession: string;
  kind: string;
  signatures: string[];
}

export interface PanelCaveat {
  text: string;
  references: PanelReference[];
}

/**
 * One family of the curated target panel a candidate's protein belongs to, lifted verbatim from the row (`PredictedTargetFamily` of `models.py`): a configuration documented elsewhere, never this cluster's
 * mode of action. `evidence_type` is the strongest among the cases and sits beside every family because half of the cases are only inferred, not tested. `documented_words` is the one sentence a view may quote.
 */
export interface PredictedTargetFamily {
  family: string;
  family_id: string;
  enzyme: string;
  ec: string[];
  documented_compounds: string[];
  documented_species: string[];
  evidence_type: TargetEvidenceType;
  evidence_types: TargetEvidenceType[];
  documented_cases: PanelCase[];
  references: PanelReference[];
  match_basis: PanelBasis[];
  documented_words: string;
  target_note?: string | null;
  caveats: PanelCaveat[];
}

/** The documented target families of a candidate (T693's panel, lifted by T694); `claim` is the panel's constant sentence (R3, the target of THIS cluster's product, is not computable). */
export interface PredictedTarget {
  families: PredictedTargetFamily[];
  claim: string;
  panel_version: string;
  panel_sha256: string;
  panel_rule_version: string;
}

/** One candidate gene of a BGC (R2, the two-allele test), copied from its `self_resistance_candidate` row. It flags the cluster; it sets no level or class of the gene, and no role but `resistance_immunity` when its documented target family matched (T826). */
export interface ResistanceCandidate {
  locus_tag: string;
  evidence_id: string;
  busco_model: string;
  busco_dataset: string | null;
  level: EvidenceLevel;
  copies_total: number;
  copies_in_bgc: number;
  copies_outside_bgc: number;
  outside_copy_locus_tags: string[];
  /** bp from the gene to the nearer boundary of the BGC's consensus span (0: touches or overruns it); `null`: not recorded. */
  nearest_boundary_distance: number | null;
  boundary_side: 'start' | 'end' | null;
  genes_from_boundary: number | null;
  in_core_extent: boolean | null;
  /** `null`: the row records none (written before T693); `predicted_target` is set exactly when `matched`. */
  target_panel_status: TargetPanelStatus | null;
  predicted_target: PredictedTarget | null;
}

/**
 * The resistance-candidate block of a BGC (`BgcAnnotationSummary.resistance_candidates`): `assessed` (an empty `candidates` is "assessed, none") or `not_assessable` (the two-allele test is undefined for the
 * input, T689 D5: a Gene Prediction single sequence holds no second allele; undefined is not negative, `not_assessable_reason` is the code and `reason` the recorded sentence).
 */
export interface BgcResistanceCandidates {
  status: ResistanceStatus;
  not_assessable_reason: string | null;
  reason: string | null;
  candidate_count: number;
  colocated_gene_count: number;
  candidates: ResistanceCandidate[];
  summary: string;
  rule_version: string;
  method: MethodLabel;
}

/**
 * The resistance-track record of a gene (`GeneAnnotation.self_resistance`), a property beside the role (a candidate whose `target_panel_status` is `matched` also gives the role `resistance_immunity`, T826). `candidate`: `true` (an R2 row), `false` (a co-located single-copy gene: recorded, never a candidate) or
 * `null` (no R2 row). `not_assessable_reason` is set, with `candidate` `null`, when the test is undefined for the input. `bacterial_amr_profile` is the Resfams profile antiSMASH matched (R1: a resemblance
 * that informs no level and sets no role). `evidence_ids` are rows no gene cites in its own `evidence_ids`; the gene rows endpoint serves them.
 */
export interface SelfResistanceAnnotation {
  candidate: boolean | null;
  busco_model: string | null;
  copies_total: number | null;
  copies_outside_bgc: number | null;
  nearest_boundary_distance: number | null;
  /** Whether the gene is in the BGC's core extent (lifted from the row's contexts, T718); `null`: the report records no core. */
  in_core_extent: boolean | null;
  target_family: string | null;
  target_panel_status: TargetPanelStatus | null;
  not_assessable_reason: string | null;
  bacterial_amr_profile: string | null;
  evidence_ids: string[];
  summary: string;
  rule_version: string;
  method: MethodLabel;
}

/**
 * Where a secreted protein would go once it is INSIDE A PLANT CELL (T831, the LOCALIZER annotator `host_localization`; `HostLocalizationAnnotation`, `BgcHostLocalization` and their parts in
 * `models.py`). **This is not the fungal cell's localization**, which is `localization_top` / `localization_set` / `secretion_class` (T481): fungi have no chloroplast, so a chloroplast call
 * here is never a statement about the fungus that secretes the protein. A recorded property BESIDE the role: it changes no `role`, `protein_class`, `reaction_class`, `ec` or `level` of the
 * gene, and no policy reads it. Both blocks are absent or `null` (not recorded) in a dataset written before the card and in a run in which the annotator did not run (the host gate: the run
 * declared no plant host), never "nothing is targeted"; `utils/annotationRecord.ts` is the one reader (`geneHostLocalization`, `bgcHostLocalization`, T831).
 */
export type HostCompartment = 'chloroplast' | 'mitochondrion' | 'nucleus';
/**
 * Whether LOCALIZER was asked about the protein: `assessed` (it ran on the mature sequence; `compartments` `[]` is then a RESULT, not missing data) or `not_assessed` (it was not asked and
 * `reason` says why: no signal peptide of SignalP 6 or TargetP 2.0, or an ambiguous residue it would replace at random). A run the host gate stopped writes no row and so no block at all.
 */
export type HostLocalizationStatus = 'assessed' | 'not_assessed';

/**
 * One compartment of the host plant cell LOCALIZER called, exactly as it printed it. `probability` and the window are the transit-peptide classifier's; the **nucleus has neither** (upstream
 * finds an NLS with a motif search and prints no probability), so for it `probability`, `start` and `end` are `null` -- never `0` -- and `motifs` names the NLS motifs. `start` and `end` are
 * 1-based inclusive **in the full protein** (the annotator added the signal peptide's length back); `mature_start` / `mature_end` are LOCALIZER's own positions in the mature sequence.
 */
export interface HostLocalizationCall {
  compartment: HostCompartment;
  probability: number | null;
  start: number | null;
  end: number | null;
  mature_start: number | null;
  mature_end: number | null;
  motifs: string[];
  evidence_id: string;
}

/**
 * A gene's block (`GeneAnnotation.host_localization`): the status and, for a gene that was not asked about, the producer's reason; the compartments called in the order chloroplast,
 * mitochondrion, nucleus; the residue the signal peptide ends at (the site the mature sequence was cut at) and the tool that recorded it; the rows behind the block and the producer's own
 * sentence, which says what the block is not.
 */
export interface HostLocalizationAnnotation {
  status: HostLocalizationStatus;
  reason: string | null;
  compartments: HostCompartment[];
  calls: HostLocalizationCall[];
  signal_peptide_end: number | null;
  signal_peptide_source: string | null;
  evidence_ids: string[];
  summary: string;
  rule_version: string;
  method: MethodLabel;
}

/** One gene of a BGC LOCALIZER called a compartment of the host plant cell for (`BgcHostLocalization.genes`); a probability is `null` for a compartment the gene does not carry and for the nucleus. */
export interface HostLocalizationGene {
  locus_tag: string;
  compartments: HostCompartment[];
  chloroplast_probability: number | null;
  mitochondrion_probability: number | null;
}

/**
 * What LOCALIZER found among the genes of one BGC (`BgcAnnotationSummary.host_localization`): a statement about proteins inside the HOST PLANT cell that sets no role, class, tier or level.
 * `genes_assessed` counts the genes it was asked about (those with a recorded signal peptide) and `genes_not_assessed` the rest, with `not_assessed_reasons` naming why; `by_compartment`
 * counts the genes called per compartment and `genes` lists the genes with a call. An empty `genes` with `genes_assessed` above 0 is a RESULT: the cluster's secreted proteins were asked
 * about and none was called.
 */
export interface BgcHostLocalization {
  genes_assessed: number;
  genes_not_assessed: number;
  by_compartment: Record<string, number>;
  not_assessed_reasons: Record<string, number>;
  genes: HostLocalizationGene[];
  summary: string;
  rule_version: string;
  method: MethodLabel;
}

/**
 * BGC Annotate's summary of a gene (spec §2.2): `GeneFeature.annotation`. `tools_run` lists the annotators that
 * searched the gene (listed with no row: searched, no hit; not listed: not run). `integrity` is null when no integrity
 * check ran on the gene. `method` is `funsuite-heuristic:annotation-reconcile`.
 */
/** T782: one source that records a gene the genome shares with a characterized gene of the same species (Swiss-Prot Fungi or a FunBGCs gene an S1 curated match pairs with it). */
export interface CharacterizedReference {
  source: 'swissprot_fungi' | 'funbgcs';
  accession: string;
  entry?: string | null;
  curated_record?: string | null;
  release?: string | null;
  organism?: string | null;
  identity?: number | null;
  q_coverage?: number | null;
  t_coverage?: number | null;
  taxon_relation?: string | null;
  symbol?: string | null;
  product?: string | null;
  name?: string | null;
  reference_locus_tags: string[];
  evidence_ids: string[];
  inference?: string | null;
}

export interface GeneAnnotation {
  locus_tag: string;
  protein_id: string | null;
  /** The BGCs that list the gene; `[]` for a gene of a Gene Prediction sequence that no BGC lists (T614: with Gene Prediction every protein Gene Prediction kept is annotated). */
  bgc_ids: string[];
  role: AnnotationRole;
  protein_class: string | null;
  /** The gene's family within its class. For a CAZyme class (T810) its catalytic family (`GH`, `CE`, `PL`; `AA`), or its carbohydrate-binding module when it has none. */
  subclass: string | null;
  /** Every CAZy family the gene carries (T810, the user's decision of 2026-11-18): dbCAN's families and the families of the CAZy consensus, each once, the catalytic families first (`AA`, `CE`, `GH`, `GT`, `PL`) and then the carbohydrate-binding modules (`CBM`), whatever the gene's class. `[]`: assessed, none. Null or absent: not assessed (dbCAN did not run and no family reached the consensus), or the report was written before T810 (not recorded). */
  cazy_families?: string[] | null;
  reaction_class: string | null;
  /** Why a gene at the level E1 has no `reaction_class` (T468, decision 61): every E1 reference it rests on has experimental evidence of its function and none shows an activity (a phenotype, a pathway, a knock-out ...; T526: a localisation alone gives no level). Null or absent: the function transfers, the gene is not E1, or the report was written before T468 (not recorded). */
  function_withheld?: string | null;
  /** The ACCEPTED EC numbers (P17, T474): an EC at least two independent method families support. A report written before the consensus holds eggNOG-mapper's unfiltered union (`ec_rule_version` null or absent). */
  ec: string[];
  /** The EC consensus behind `ec` (T474); absent or `[]` in a report written before it. */
  ec_votes?: EcVote[];
  /** The P17 rule that decided `ec` and `ec_votes` (`"2"` since T468, `"1"` before); null or absent before T474. */
  ec_rule_version?: string | null;
  level: EvidenceLevel;
  /** T437 (decision 56): the level the gene would have without its hits to references of the same strain or species (`ref_hit` rows flagged `non_independent`); equal to `level` when it rests on none. Null or absent: not assessed (the genome's taxon is not recorded, a hit's relation is not assessed, or the report was written before T437). */
  level_independent?: EvidenceLevel | null;
  integrity: IntegrityStatus | null;
  /** T820 (vocabulary 1.27.0): which integrity check `integrity` is the verdict of; `null` or absent: no check applies (`not_applicable`), none ran, or a report written before T820 (not recorded, never inferred). */
  integrity_kind?: IntegrityKind | null;
  /** T824 (policies 1.54.0): where the verdict comes from; `pirsr` is InterProScan's PIRSR, positive only (it gives competent and never a loss, and only to a gene no other source reads); `null` or absent: no verdict, or a report written before T824. */
  integrity_source?: IntegrityVerdictSource | null;
  /** Whether a residue check of the integrity check read the gene of an E1 call (T438, policies 1.26.0): set only on an E1 gene; `false` carries the flag `e1_without_integrity_check`; `null` for a gene that is not E1, whose class is no enzyme family, that is no enzyme (no enzyme class, accepted EC number, reaction class or enzymatic role: it has no catalytic residue to check and carries no flag; a report written before policies 1.63.0 flagged it) or a report written before T438. */
  integrity_checked?: boolean | null;
  localization: string | null;
  /**
   * T481: the called label of the highest probability, and the called labels sorted alphabetically (`; `-joined); the share of the
   * protein DeepLoc's Fast model read and whether it is under the policy's minimum (0.5); the GPI proxy's reading, recorded whether or
   * not the proxy is used; the secretion class and why. Absent (not recorded) in a dataset written before the card, `null` where the
   * annotator made no call.
   */
  localization_top?: string | null;
  localization_set?: string | null;
  localization_fraction_read?: number | null;
  localization_partial_sequence?: boolean | null;
  /**
   * The transmembrane segments of the first TM source that assessed the protein. `null` is NOT ASSESSED, never zero helices: no TM source
   * ran, or (T501, flag `tm_topology_not_assessed`) DeepTMHMM2 gave the protein no full-length topology and no other source did. An
   * integer is a count, `0` included. Read only through `utils/annotationRecord.ts`.
   */
  tm_count: number | null;
  gpi_proxy?: GpiProxyReading | null;
  secretion_class?: SecretionClass | null;
  secretion_reasons?: SecretionReason[];
  flags: AnnotationFlag[];
  conflicts: AnnotationConflict[];
  evidence_ids: string[];
  tools_run: string[];
  /**
   * T475 (decision 58 U3): the input file's gene name (FunSuite assigns none); the gene's final `product` and where it comes from
   * (`input_annotation`: the input's own product, kept verbatim; `funsuite:<rule>`: the name FunSuite predicted; `none`:
   * "hypothetical protein"); the name FunSuite predicts for every gene beside it (policy P18, T476: null for a gene no rung names), its source,
   * its evidence rows, the version of the naming rule and the INSDC `/inference` values that cite the evidence. Absent (not
   * recorded) in a dataset written before the card, never inferred.
   */
  gene_name?: string | null;
  product?: string | null;
  product_source?: string | null;
  predicted_product?: string | null;
  predicted_product_source?: string | null;
  predicted_product_evidence_ids?: string[];
  predicted_product_rule_version?: string | null;
  predicted_product_inferences?: string[];
  /**
   * T782 (policy P18 rung N0b): a gene that is the same protein as a characterized gene of the same species takes the symbol Swiss-Prot Fungi (`GN Name=`) or FunBGCs (curated label) records:
   * `gene_symbol`, its source (`swissprot_fungi:<accession>` or `funbgcs:<PROT id>`), the rows it rests on and the INSDC `/inference` values that cite them; `characterized_references` records every
   * source that qualifies with its own symbol and product. A property beside `gene_name` (the input's), never evidence. Absent (not recorded) in a dataset written before the card.
   */
  gene_symbol?: string | null;
  gene_symbol_source?: string | null;
  gene_symbol_evidence_ids?: string[];
  gene_symbol_inferences?: string[];
  characterized_references?: CharacterizedReference[];
  /** T686 (policy P19): the virulence axis, a property beside the role; absent or `null` in a dataset written before the card, and for a gene no virulence annotator or cargo row reached. */
  virulence?: VirulenceAnnotation | null;
  /** T694 (policy P6): the resistance track's record of the gene, a property beside the role; absent or `null` in a dataset written before the card, and for a gene the resistance annotators wrote no row for. */
  self_resistance?: SelfResistanceAnnotation | null;
  /**
   * T831: where this gene's protein would go once it is INSIDE A PLANT CELL (LOCALIZER), a property beside the role that sets none. NOT the fungal cell's localization (`localization_top`,
   * `localization_set`, `secretion_class`). Absent or `null` in a dataset written before the card and in a run the host gate stopped (the run declared no plant host), never "nothing is targeted".
   */
  host_localization?: HostLocalizationAnnotation | null;
  summary: string;
  method: MethodLabel;
}

/** The sources of a BGC's analogue (`MIBIG_ANALOGUE_SOURCES` of `models.py`): KnownClusterBlast, the fungal entries of MIBiG 5.0rc1 (`reference_homology`, T480) and, since T598, the entries of FunBGCs (`funbgcs_entry`, the `funbgcs_entry_similarity` rows of `reference_homology`). */
export type MibigAnalogueSourceName = 'knownclusterblast' | 'reference_homology' | 'funbgcs_entry';

/**
 * One curated reference that may name a BGC (T480, T598; `MibigAnalogueHit` of `models.py`, data dictionary §8.E): an eligible `mibig_hit`, `mibig_entry_similarity` or
 * `funbgcs_entry_similarity` row. `source` `funbgcs_entry` is an entry of FunBGCs (`FBGC00189`), not of MIBiG: its `release` is FunBGCs' own pinned snapshot. Similarity, never an
 * identification or a novelty claim.
 */
export interface MibigAnalogueHit {
  accession: string;
  name: string | null;
  source: MibigAnalogueSourceName;
  release: string;
  release_status: 'final' | 'pre-release';
  similarity_one_to_one: number | null;
  ref_genes_total: number | null;
  ref_genes_matched: number | null;
  label_eligible: boolean | 'borderline';
  /** T437: the relation of the entry's organism to the genome (`R0` to `R5`) and whether the entry is of the same strain or species (`non_independent`). Null or absent: not assessed (no genome taxon, a KnownClusterBlast hit, or a summary from before the card). */
  taxon_relation?: string | null;
  non_independent?: boolean | null;
  evidence_id: string;
}

/**
 * A BGC's analogue across KnownClusterBlast (MIBiG 4.0 or 5.0rc1, whichever the hit records: since T536 antiSMASH reads the 5.0rc1 build where setup made it), the fungal entries of MIBiG 5.0rc1, a pre-release
 * (T480), and, since T598, the entries of FunBGCs (`MibigAnalogue` of `models.py`; the field keeps the name `mibig_analogue`): `chosen` (`analogue` and the other eligible hits in `alternatives`), `none_eligible` (a source
 * ran and no hit may name the BGC) or `not_assessed` (no source ran). `sources` says which source ran, `judged` and `eligible`
 * count the hits of each; `judged_below_floor` (T523) counts the entries a source judged and did not write as a row because fewer than
 * `mibig_entry_min_matched_genes` (`funbgcs_entry_min_matched_genes`) genes of the BGC were matched to them (none could be eligible; they count for `known_cluster`), absent
 * in a summary written before it (not recorded, never zero); `known_cluster` is `curated_match` or `weak_similarity`, and it is
 * never a novelty claim. Absent in a summary written before the card. **A summary written before T598 has two keys in each per-source record** (`knownclusterblast`, `reference_homology`): the
 * `funbgcs_entry` key is then absent, which says nothing of FunBGCs (not recorded, never "did not run").
 */
export interface MibigAnalogue {
  status: 'chosen' | 'none_eligible' | 'not_assessed';
  analogue: MibigAnalogueHit | null;
  alternatives: MibigAnalogueHit[];
  sources: Partial<Record<MibigAnalogueSourceName, boolean>>;
  judged: Partial<Record<MibigAnalogueSourceName, number>>;
  judged_below_floor?: Partial<Record<MibigAnalogueSourceName, number>> | null;
  eligible: Partial<Record<MibigAnalogueSourceName, number>>;
  known_cluster: 'curated_match' | 'weak_similarity' | null;
  method: MethodLabel;
  rule: string;
}

/** The labels of a curated match (T600, `CURATED_MATCH_LABELS` of `models.py`): S1 `same_cluster`, S2 `orthologous_cluster`, S3 `related_partial`, S4 `weak`. A smaller number is a stronger claim. */
export type CuratedMatchLabel = 'S1' | 'S2' | 'S3' | 'S4';
export type CuratedMatchLabelName = 'same_cluster' | 'orthologous_cluster' | 'related_partial' | 'weak';
export type CuratedMatchSource = 'mibig' | 'funbgcs';
export type CuratedGeneRole = 'backbone' | 'tailoring' | 'transport' | 'regulation' | 'unknown';

/** A gene of a curated reference cluster with its role (`CuratedReferenceGene` of `models.py`, data dictionary §8.E7; `funsuite-heuristic:reference-gene-role`). */
export interface CuratedReferenceGene {
  reference: string;
  name: string | null;
  role: CuratedGeneRole;
  role_basis: 'mibig_function' | 'mibig_biosynthesis' | 'name_keyword' | 'none';
  rule: string | null;
  order: number | null;
  searchable: boolean;
}

/** The entry's organism and its relation to the genome, by NCBI taxid (`CuratedMatchTaxon`, §8.E8). */
export interface CuratedMatchTaxon {
  taxid: number | null;
  name: string | null;
  relation: string;
  relation_name: string;
  basis: string | null;
  non_independent: boolean | null;
}

/** The backbone of a match (`CuratedMatchBackbone`, §8.E9). */
export interface CuratedMatchBackbone {
  basis: 'reference_role' | 'query_core_gene' | 'none';
  reference_genes: number;
  matched: number;
  missing: number;
  hit: boolean;
  /** T510: a RiPP entry whose backbone no pair reached, so the check was waived (absent in a report written before T510). */
  ripp_exempt?: boolean;
  identity_min: number | null;
  identity_mean: number | null;
}

/** Which rule gave a curated-match label (T737): `thresholds` (S1 to S4) or `own_strain_near_identical` (the user's rule of 2026-11-07, board decision 83). */
export type CuratedMatchLabelBasis = 'thresholds' | 'own_strain_near_identical';

/** One database's account of a match (`CuratedMatchSourceRecord`, §8.E6): the entry, how it was judged and the label it earns alone. */
export interface CuratedMatchSourceRecord {
  source: CuratedMatchSource;
  accession: string;
  entry_label: string | null;
  release: string | null;
  entry_status: 'active' | 'retired' | 'pending' | 'not_in_table';
  decides: boolean;
  not_deciding_reason: string | null;
  label: CuratedMatchLabel;
  label_failed: Record<string, string[]>;
  /** The rule that gave the label (T737): the S1 to S4 thresholds, or the own-strain rule (an entry of the genome's own strain with near-identical matched genes). Absent in a report written before T737 (read as `thresholds`). */
  label_basis?: CuratedMatchLabelBasis;
  /** The S1 checks the thresholds would have failed and the own-strain rule waived (`[]` or absent for the thresholds). */
  label_waived?: string[];
  supercluster: Record<string, unknown> | null;
  taxon: CuratedMatchTaxon;
  reference_genes: number | null;
  reference_genes_matched: number;
  reference_coverage: number | null;
  mean_identity: number | null;
  backbone: CuratedMatchBackbone;
  missing_genes: CuratedReferenceGene[];
  missing_by_role: Record<string, number>;
  query_genes_paired: string[];
  query_genes_unpaired: string[];
  collinearity: Record<string, unknown> | null;
  collinearity_basis: 'funbgcs_pairs' | 'knownclusterblast_pairs' | 'not_available';
  curated: Record<string, unknown>;
  corroboration: Record<string, unknown>[];
  t479_label_eligible: boolean | 'borderline' | null;
  evidence_ids: string[];
}

/** One piece of curated evidence as the source records it (`CuratedEvidenceItem`, §8.E12, T601). */
export interface CuratedEvidenceItem {
  method: string | null;
  details: string | null;
  references: string[];
}

/** A bioactivity MIBiG curated for a compound (`CuratedBioactivity`, §8.E13, T601). */
export interface CuratedBioactivity {
  name: string;
  observed: boolean | null;
  references: string[];
}

/**
 * A compound of a record's merged compound set (`CuratedMatchCompound`, §8.E10). T601: every compound is a record and none is a headline; an S1 or S2 record stores the curated fields
 * (`null` or empty where the sources record none), an S3 record names and classes, an S4 record none; a BGC summary's copy keeps the identity and `classes` only.
 */
export interface CuratedMatchCompound {
  key: string;
  name: string;
  inchikey: string | null;
  structure_source: string;
  sources: string[];
  synonyms: string[];
  smiles: string | null;
  formula: string | null;
  mass: number | null;
  structure_conflict: boolean | null;
  stereo_discrepancy: boolean | null;
  reason: string | null;
  database_ids: string[];
  classes: string[];
  bioactivities: CuratedBioactivity[];
  evidence: CuratedEvidenceItem[];
}

/** A gene of the reference entry mapped to the BGC through the match's pairs (`CuratedMappedGene`, §8.E14, T601): `mapped` false is "unpaired". */
export interface CuratedMappedGene {
  gene: string;
  query_locus: string | null;
  mapped: boolean;
  identity: number | null;
}

/** A domain MIBiG curated in a biosynthesis module (`CuratedModuleDomain`, §8.E15, T601). */
export interface CuratedModuleDomain {
  kind: string;
  type: string | null;
  subtype: string | null;
  gene: CuratedMappedGene | null;
  active: boolean | null;
  substrates: Record<string, unknown>[];
  evidence: CuratedEvidenceItem[];
  references: string[];
}

/** A biosynthesis module of a MIBiG entry (`CuratedModule`, §8.E16, T601). */
export interface CuratedModule {
  name: string | null;
  type: string | null;
  active: boolean | null;
  genes: CuratedMappedGene[];
  domains: CuratedModuleDomain[];
}

/** The biosynthesis section of the MIBiG entry of a record (`CuratedBiosynthesis`, §8.E17, T601). */
export interface CuratedBiosynthesis {
  entry: string;
  classes: Record<string, unknown>[];
  modules: CuratedModule[];
  paths: Record<string, unknown>[];
}

/** What a source records of one reference gene a pair maps to a gene of the BGC (`CuratedGeneFunction`, §8.E18, T601): a fact about the REFERENCE gene (`scope`), never a function of the BGC's gene. */
export interface CuratedGeneFunction {
  source: CuratedMatchSource;
  accession: string;
  gene: CuratedMappedGene;
  name: string | null;
  product: string | null;
  functions: string[];
  evidence: CuratedEvidenceItem[];
  scope: 'reference_gene';
}

/** The evidence that one locus of a MIBiG entry makes the compound (`CuratedLocusEvidence`, §8.E19, T601). */
export interface CuratedLocusEvidence {
  accession: string;
  start: number | null;
  end: number | null;
  evidence: CuratedEvidenceItem[];
}

/** What a curated source says of an entry behind a record, for citation (`CuratedSourceFacts`, §8.E20, T601). */
export interface CuratedSourceFacts {
  source: CuratedMatchSource;
  accession: string;
  version: string | null;
  status: string;
  retirement_reasons: string[];
  organism: string | null;
  taxid: number | null;
  quality: string | null;
  completeness: string | null;
  locus_evidence: CuratedLocusEvidence[];
  references: string[];
  pmid: string | null;
  doi: string | null;
  url: string | null;
}

/** Every curated fact a record's entries hold beyond the compounds (`CuratedMatchFacts`, §8.E21, T601): `full` (S1, S2) or `names_classes` (S3); an S4 record has none. */
export interface CuratedMatchFacts {
  level: 'full' | 'names_classes';
  biosynthesis: CuratedBiosynthesis | null;
  gene_functions: CuratedGeneFunction[];
  source_facts: CuratedSourceFacts[];
  method: MethodLabel;
}

/** ONE consolidated record of a locus (`CuratedMatchRecord`, §8.E5): a MIBiG entry and the FunBGCs entry the crosswalk puts at the same locus, never two votes. */
export interface CuratedMatchRecord {
  record_id: string;
  mibig: string | null;
  funbgcs: string | null;
  crosswalk: Record<string, unknown> | null;
  label: CuratedMatchLabel;
  label_name: CuratedMatchLabelName;
  label_source: 'mibig' | 'funbgcs' | 'both' | 'none';
  /** The rule that gave the record's label (T737): `thresholds` when any source that gave it did so by the thresholds. Absent in a report written before T737 (read as `thresholds`). */
  label_basis?: CuratedMatchLabelBasis;
  source_labels: Record<CuratedMatchSource, CuratedMatchLabel | null>;
  deciding_sources: CuratedMatchSource[];
  claim: 'curated_compound_set' | 'curated_analogue' | 'analog_of' | 'none';
  propagates: string[];
  source_records: CuratedMatchSourceRecord[];
  compounds: CuratedMatchCompound[];
  facts: CuratedMatchFacts | null;
  detail: 'full' | 'summary';
  name_agreement: 'agree' | 'substring' | 'differ' | 'one_source' | 'no_name';
  flags: string[];
  non_independent: boolean | null;
  rule_version: string;
  roles_version: string;
  method: MethodLabel;
}

/** A record of a BGC in brief (`CuratedMatchBrief`, §8.E11). */
export interface CuratedMatchBrief {
  record_id: string;
  mibig: string | null;
  funbgcs: string | null;
  label: CuratedMatchLabel;
  reference_coverage: number | null;
  names: string[];
  evidence_id: string | null;
}

/** Whether the curated match was looked up for a BGC (`CuratedMatchLookup`, §8.E3, decision 52): `not_searched` says nothing about curated matches, never "no match". */
export interface CuratedMatchLookup {
  state: 'searched' | 'not_searched';
  reason: string;
  inputs: Record<string, boolean>;
  entries_judged: number;
  entries_below_floor: number;
}

/**
 * A BGC's curated match (`CuratedMatch`, §8.E4, T600): S1 to S4 from the consolidated records of the loci it matches in MIBiG 5.0rc1 and FunBGCs. `known_cluster` follows the label (S1 and S2
 * `curated_match`, S3 and S4 `weak_similarity`, a BGC searched with no record and no hit `no_reference_match`); never a novelty claim. `utils/annotationRecord.ts` `curatedMatch()` is its one reader.
 */
export interface CuratedMatch {
  label: CuratedMatchLabel | null;
  label_name: CuratedMatchLabelName | null;
  known_cluster: 'curated_match' | 'weak_similarity' | 'no_reference_match' | null;
  best: CuratedMatchRecord | null;
  best_evidence_id: string | null;
  others: CuratedMatchBrief[];
  records_by_label: Record<CuratedMatchLabel, number>;
  weak_not_listed: number;
  rule_version: string;
  method: MethodLabel;
}

/** How a predicted BGC lies in the Starship element it is on (T685): wholly inside it, or overlapping it (with the overlapping fraction). */
export type StarshipContainment = 'contained' | 'partial';

/**
 * Where a predicted BGC lies in its Starship element (T686 reads T685's `starship_cargo_bgc` row; `BgcStarshipCargo` of `models.py`): a POSITION and nothing else. It changes no class, tier,
 * detector or role of the BGC and says nothing about how the cluster arrived or what it does. `family` is the family Starbase's comment gives (`null` without it). A BGC exists only
 * because a detector called it (T823): a report written before it may carry a key of the removed rule, which the server ignores and this type does not hold. `evidence_id` is the BGC-level row.
 */
export interface BgcStarshipCargo {
  element: string;
  family: string | null;
  element_source: string | null;
  containment: StarshipContainment;
  overlap_fraction: number | null;
  assembly_accession: string | null;
  assembly_accession_basis: string | null;
  evidence_id: string;
  rule_version: string | null;
  method: MethodLabel;
}

/**
 * BGC Annotate's summary of a BGC (spec §2.2): `ConsolidatedBGC.annotation`. The counts have every role and level
 * key (0 for none); `integrity_fraction` is competent / assessed genes (null when none was assessed);
 * `unknown_fraction` is (unknown + unknown_conserved) / genes. `nearest_captain` is the BGC's
 * `mobilome.nearest_captain` as the consolidation recorded it; `tools_run` is `[]` when the run ran no annotator.
 * `mibig_analogue` (T480) is absent in a summary written before it, which says nothing; `utils/annotationRecord.ts` `mibigAnalogue()` is its one reader (T524). `curated_match_lookup` and `curated_match` (T600) likewise (`curatedMatch()`).
 */
export interface BgcAnnotationSummary {
  bgc_id: string;
  locus_tags: string[];
  role_counts: Record<AnnotationRole, number>;
  level_counts: Record<EvidenceLevel, number>;
  /** T437: `level_counts` of the genes' `level_independent`; null or absent when any gene of the BGC has none (not assessed, or a report from before the card). */
  level_counts_independent?: Record<EvidenceLevel, number> | null;
  tailoring_profile: Record<string, number>;
  tf_families: string[];
  tc_families: string[];
  integrity_fraction: number | null;
  unknown_fraction: number | null;
  context_rows: Record<string, AnnotationEvidence>;
  nearest_captain: CaptainProximity | null;
  tools_run: string[];
  mibig_analogue?: MibigAnalogue | null;
  /** T600: whether the curated match was looked up for the BGC (decision 52) and the match itself; absent in a summary written before the card, which says nothing. `utils/annotationRecord.ts` `curatedMatch()` is the one reader. */
  curated_match_lookup?: CuratedMatchLookup | null;
  curated_match?: CuratedMatch | null;
  /** T686: where the BGC lies in its Starship element (T685's row); a position only. Absent or `null` when there is no row (a genome input is not assessable) or in a summary written before the card: never "not cargo". */
  starship_cargo?: BgcStarshipCargo | null;
  /** T694 (policy P6): the BGC's resistance-candidate block, a statement about the cluster (the block sets no role; a candidate gene it lists may carry `resistance_immunity` by T826's rule). Absent or `null`: not recorded (written before the card, or `self_resistance` did not run), never "no candidate". */
  resistance_candidates?: BgcResistanceCandidates | null;
  /**
   * T831: what LOCALIZER found among the BGC's genes -- the secreted proteins that would reach a compartment of the HOST PLANT cell. A statement about proteins inside a plant cell that sets
   * no role, class, tier or level. Absent or `null`: not recorded (written before the card, or `host_localization` did not run, which under a host context that is not `plant` or `both` is
   * every run), never "nothing is targeted".
   */
  host_localization?: BgcHostLocalization | null;
  method: MethodLabel;
}

/**
 * The summary of a BGC as the dataset carries it (T350, decision 42): `BgcAnnotationSummary` without the fields in
 * `BGC_ANNOTATION_NOT_IN_DATASET` of `models.py`, which is `context_rows` (70 % of the bytes of the NC_007199.1 dataset). The
 * page gets them from `GET /api/results/annotation-context`. A dataset written before T350 and opened from a file may still hold
 * `context_rows` here; `utils/annotationRecord.ts` reads them when they are there.
 */
export type BgcAnnotationInDataset = Omit<BgcAnnotationSummary, 'context_rows'> & { context_rows?: Record<string, AnnotationEvidence> };

/**
 * The body of `GET /api/results/annotation-context?sample=<sample>&bgc=<bgc id>` (T350, `BgcContextRows` of `models.py`): the
 * BGC-level evidence rows of one BGC from the sample's `bgc_annotate/bgc_annotate.json`, by evidence id, in the report's order.
 * `count` is the number of rows; `source` is the report's path inside the sample's results tree.
 */
export interface BgcContextRowsResponse {
  sample: string;
  bgc_id: string;
  count: number;
  context_rows: Record<string, AnnotationEvidence>;
  source: string;
}

/**
 * The body of `GET /api/results/annotation-evidence?sample=<sample>&bgc=<bgc id>` (T352, `BgcGeneEvidenceRows` of `models.py`): the
 * gene evidence rows behind the summaries of one BGC's genes, read from the sample's evidence tables
 * (`bgc_annotate/evidence/<annotator>.tsv`, `tables` lists those read, relative to the sample's results tree). `gene_rows` is, for
 * each gene of the BGC that has a row, its rows by evidence id: the ones its summary cites (`evidence_ids`, which holds the ids of its
 * flags and conflicts too) that the tables hold for the gene, in the order the summary lists them. An id the summary cites that has no
 * row here is an id the tables hold no row for. `count` is the number of rows in all.
 */
export interface BgcGeneEvidenceRowsResponse {
  sample: string;
  bgc_id: string;
  count: number;
  gene_rows: Record<string, Record<string, AnnotationEvidence>>;
  tables: string[];
}

/** One flat export in the listing of `GET /api/results/annotation-exports` (T368, `AnnotationExportFile` of `models.py`). */
export interface AnnotationExportFile {
  name: string;
  kind: 'bgc_table' | 'gff3' | 'gene_table' | 'compound_table';
  size_bytes: number;
}

/** One per-BGC GenBank in that listing (`AnnotationExportGenbank` of `models.py`): `clusters/<bgc_id>.gbk`. */
export interface AnnotationExportGenbank {
  name: string;
  bgc_id: string;
  size_bytes: number;
}

/**
 * The body of `GET /api/results/annotation-exports?sample=<sample>` (T368, board decision 51, `AnnotationExports` of `models.py`): BGC
 * Annotate's exports of the summaries in the flat formats of the consolidation, which are the outputs that carry them (`consolidated/` is
 * BGC Mining's and is never rewritten). `files` are the BGC table, the GFF3 and the gene table the directory holds, `genbank` one GenBank
 * per BGC, `archive` the `file` that asks for all of them in one ZIP; `dir` is the exports directory inside the sample's results tree.
 * The listing is read from the directory: a file is listed because it is there.
 */
export interface AnnotationExportsResponse {
  sample: string;
  dir: string;
  files: AnnotationExportFile[];
  genbank: AnnotationExportGenbank[];
  archive: string;
}

/**
 * One tool run of BGC Annotate in `metadata.bgc_annotate` of the dataset (T432, board decision 52, `AnnotationRunState` of `models.py`): the
 * report's `AnnotationToolRun` cut down to the annotator, the tool, how it ended (`done`, `failed`, `not_requested`), the reason the report
 * records for the last two (copied unchanged), the tool's version and the proteins searched and with a row.
 */
export interface AnnotationRunState {
  annotator: string;
  tool: string;
  status: 'done' | 'failed' | 'not_requested';
  reason?: string | null;
  tool_version?: string | null;
  keys_searched?: number | null;
  keys_with_rows?: number | null;
}

/** The summaries the merge could not place in the dataset (`AnnotationSummariesNotPlaced` of `models.py`): the report was written for another BGC Mining result. */
export interface AnnotationSummariesNotPlaced {
  bgcs: number;
  genes: number;
  first: string;
}

/**
 * How BGC Annotate's run ended, as the dataset records it (T432, `BgcAnnotateStates` of `models.py`): `metadata.bgc_annotate`, put there by the
 * server's merge when the sample has a BGC Annotate report (the summaries on the genes and BGCs carry none of it). `tool_runs` is the report's, in
 * its order, reconciliation's run (`annotation_reconcile`) included; `utils/annotationRecord.ts` reads it. Absent for a sample with no report and for
 * a dataset opened from a file written before it.
 */
export interface BgcAnnotateStates {
  status: 'annotated' | 'no_annotator_run';
  reconciliation_version?: string | null;
  tool_runs: AnnotationRunState[];
  not_placed?: AnnotationSummariesNotPlaced | null;
}

/**
 * The part of the report's own `metadata.reconciliation` that the server's merge copies into the dataset (T505, data dictionary §8.O):
 * `metadata.reconciliation.secretion`, reconciliation's record of the classical-secretion class (`docs/bgc_annotate.md` §14.10). The page quotes
 * the GPI proxy's calibration, its minimum PPV, the run's sentence for each case of its use and the share of the protein under which a call is
 * partial; `utils/annotationRecord.ts` (`secretionRecord`) is its one reader. Absent for a report written before T481 and for a dataset opened from a
 * file written before T505.
 */
export interface SecretionRecord {
  method: string;
  level_hint: string;
  sets_role: boolean;
  genes_by_class: Record<string, number>;
  genes_without_class: number;
  genes_by_reason: Record<string, number>;
  gpi_proxy: {
    method: string;
    rule: string;
    minimum_ppv: number;
    /** `null`: the proxy was never measured. */
    calibration: {
      sha256: string;
      deeploc_model: string | null;
      deeploc_version: string | null;
      measured_on: string | null;
      set: string | null;
      positives: number | null;
      negatives: number | null;
      sensitivity: number | null;
      ppv: number | null;
    } | null;
    /** The run's sentence for each case of the proxy's use (`used: ...` / `not used: ...`) and the genes it concerned. */
    genes_by_usability: Record<string, number>;
    readings: Record<string, number>;
    note: string;
  };
  localization: { partial_sequence_min_fraction: number; partial_sequence_genes: number; plastid_only_genes: number };
}

/**
 * The part of the report's own `metadata.reconciliation` that holds the virulence axis (T686, policy P19, data dictionary §8.O): copied by the merge into the dataset's
 * `metadata.reconciliation.virulence`, unchanged and without any gene. `annotators` says what became of each annotator of the axis (`ran`, `failed`, `not_requested` or `not_in_run`) with
 * the reasons the report records for a tool run that did not finish; `release_gate` is T688's gate; `classifier_calibration.constants` are `null` until T688 records one. `utils/annotationRecord.ts` `virulenceRun` is its one reader (T687); absent for a report written before the card.
 */
export interface VirulenceRunRecord {
  status: 'assessed' | 'not_assessed';
  method: string;
  rule_version: string;
  policy: string;
  host_context: VirulenceHostTrack;
  annotators: Record<string, { state: 'ran' | 'failed' | 'not_requested' | 'not_in_run'; not_done: Array<{ tool: string; status: string; reason: string | null }> }>;
  annotators_ran: string[];
  not_run: Array<{ annotator: string; state: string; reasons: string[] }>;
  genes_with_block: number;
  by_association: Record<VirulenceAssociation | 'not_assessed', number>;
  by_evidence_kind: Record<VirulenceEvidenceKind, number>;
  release_gate: { open: boolean; host_track: VirulenceHostTrack; requires: string[]; recorded: string[]; missing: string[]; names: Record<string, string>; supported_withheld_genes: number; note: string };
  classifier_calibration: { constants: Record<string, Record<string, unknown>>; rows_raised: number; note: string };
  secretion_gate: { reads: string; raises_for: string[]; rows_raised: number; rows_lowered: number; lowering_allowed: boolean; lowering_requires: string[]; note: string };
  correlated_sources: { genes_with_correlated_rows: number; rows_counted_once: number };
  effector_candidates: number;
  starship: { genes_with_cargo_row: number; genes_with_cargo_and_a_claim: number; bgcs_with_cargo_row: number };
  note: string;
}

/**
 * The part of the report's own `metadata.reconciliation` that holds the resistance track (T694, policy P6, data dictionary §8.O): copied by the merge into the dataset's `metadata.reconciliation.resistance`,
 * unchanged and without any gene. `status` is `assessed`, `not_assessable` (the test is undefined for the input; `not_assessable_reason` and `reason` say why) or `not_recorded` (the annotator did not run or
 * failed: its state and reasons are in `annotator`). `contract` states the types that set no role and the guard and cap of each. Absent for a report written before the card.
 */
export interface ResistanceRunRecord {
  status: ResistanceStatus | 'not_recorded';
  method: string;
  rule_version: string;
  policy: string;
  annotator: { name: string; state: 'ran' | 'failed' | 'not_requested' | 'not_in_run'; reasons: string[] };
  not_assessable_reason?: string;
  reason?: string;
  genes_with_block: number;
  bgcs_with_block: number;
  bgcs_with_candidates: number;
  candidate_genes: number;
  colocated_genes: number;
  genes_with_bacterial_amr_profile: number;
  candidates_by_target_panel_status: Record<TargetPanelStatus | 'not_recorded', number>;
  /**
   * T696 (policy P6, data dictionary §8.O): the release gate of the track. `open` only when measurements 1, 2 and 3 are recorded and the error rate of measurement 1 is approved
   * (`surfaced_as_prioritisation`); the web draws the BGC-level block, the step page's value and the overview column only then. Absent from a report written before T696.
   */
  release_gate?: {
    state: 'open' | 'closed';
    surfaced_as_prioritisation: boolean;
    requires: string[];
    recorded: string[];
    missing_measurements: string[];
    awaiting: string[];
    error_rate_approved: boolean;
    no_role_effect: string;
  };
  contract: {
    types: Record<string, { max_level: EvidenceLevel; never_informs_level: boolean; capped_at: EvidenceLevel | null; named_by_a_class: boolean }>;
    role_guarded: string;
    note: string;
  };
  note: string;
}

/**
 * The kinds of family `metadata.reconciliation.family_names` names (T791, data dictionary §8.O): a regulator's family (`tf_family`: an InterPro, Pfam, PANTHER or CDD accession of the package's list), a TCDB
 * family or subfamily (`tc_family`), a P450's PANTHER family or subfamily (`panther_family`), a MEROPS family (`merops_family`), a CAZy family (`cazy_family`) and one of the six CAZy classes (`cazy_class`).
 */
export type FamilyNameKind = 'tf_family' | 'tc_family' | 'panther_family' | 'merops_family' | 'cazy_family' | 'cazy_class';

/**
 * The name of one family id that a gene or BGC summary cites (`FamilyNameEntry` of `models.py`, T791). `name` is what a row of the run or the package's list records, `null` where nothing does (never made up);
 * `source` the method of the row (or the package table) the facts were read from; `release` the release the source states; `parent` the id of the entry this one is a part of (a PANTHER or TCDB subfamily of its
 * family, a CAZy family of its class; a subfamily has no name of its own); `status` the family list's word for a regulator's accession (`current`, `deleted`: InterPro has deleted it); `catalytic_type` and
 * `clan` a MEROPS family's.
 */
export interface FamilyNameEntry {
  id: string;
  kind: FamilyNameKind;
  name: string | null;
  source: string | null;
  release: string | null;
  parent: string | null;
  status: string | null;
  catalytic_type: string | null;
  clan: string | null;
}

/**
 * The names of the families a report cites (`metadata.reconciliation.family_names` of the dataset, T791: the server's pass-through of BGC Annotate's own record, which reconciliation's runner derives on every run
 * from every evidence row of the run and the package's list of regulator families; `FamilyNamesRecord` of `models.py`). `utils/familyNames.ts` is its one reader. Absent for a report written before the card
 * and for a dataset opened from a file written before it: a view then shows the id alone.
 */
export interface FamilyNamesRecord {
  method: string;
  rule_version: string;
  families: FamilyNameEntry[];
}

/** The three aspects of the Gene Ontology: the unit within which `metadata.reconciliation.go_terms` corrects its p-values (T792, data dictionary §8.Q). */
export type GoNamespace = 'biological_process' | 'molecular_function' | 'cellular_component';

/** Whether the GO block was made (`assessed`) or not (`not_assessed`: no GO source finished in the run, the pinned ontology cannot be read; `reason` says which). */
export type GoTermsStatus = 'assessed' | 'not_assessed';

/** `genome`: a whole genome (BGC Annotate annotates the genes of its clusters); `starship`: a Gene Prediction input (every gene of the element is annotated). */
export type GoInputKind = 'genome' | 'starship';

/** The genes the test is made against: the genes of the clusters that carry a term (`cluster_genes`, a genome) or the genes of the element that carry one (`element_genes`, a Gene Prediction input). */
export type GoReferenceSet = 'cluster_genes' | 'element_genes';

/** A group of genes tested: the clusters of one consensus class (`class`, a genome) or one detected cluster (`cluster`, a Gene Prediction input). */
export type GoGroupKind = 'class' | 'cluster';

/** The `go_term` rows the counts were made from (`GoRowCounts` of `models.py`): `read` by annotator, of which `not_current`, `tagged` and `used` add up to the total. */
export interface GoRowCounts {
  read: Record<string, number>;
  not_current: number;
  tagged: number;
  used: number;
}

/** The numbers and choices the block was made with, as applied (`GoTermsParameters` of `models.py`; `TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]`). */
export interface GoTermsParameters {
  alpha: number;
  min_genes: number;
  slim_subset: string;
  lowest_listed: number;
  test: 'hypergeometric_upper_tail';
  correction: 'benjamini_hochberg_within_group_and_namespace';
}

/** One GO term tested for one group (`GoTermTest` of `models.py`): the counts, the p-value and its Benjamini-Hochberg adjustment, and `lead` (the first term of its line of descent). */
export interface GoTermTest {
  id: string;
  name: string;
  namespace: GoNamespace;
  group_genes: number;
  group_size: number;
  set_genes: number;
  set_size: number;
  p: number;
  p_adjusted: number;
  lead: boolean;
}

/** The test of one group of genes (`GoGroupTest` of `models.py`): `terms` are the terms below alpha, `lowest` the lowest p-values of a group with none. */
export interface GoGroupTest {
  group: string;
  group_kind: GoGroupKind;
  clusters: number;
  genes: number;
  annotated: number;
  terms_tested: number;
  significant: number;
  terms: GoTermTest[];
  lowest: GoTermTest[];
}

/** One term of the GO slim and the genes that carry it (`GoSlimTerm` of `models.py`): `cluster` of them lie in a detected cluster, `rest` do not. */
export interface GoSlimTerm {
  id: string;
  name: string;
  namespace: GoNamespace;
  cluster: number;
  rest: number;
}

/** The genes by term of one GO slim (`GoSlimCounts` of `models.py`). */
export interface GoSlimCounts {
  subset: string;
  terms: GoSlimTerm[];
}

/**
 * The GO terms of the genes of a report, counted by GO slim and tested for over-representation (`metadata.reconciliation.go_terms` of the dataset, T792: the server's pass-through of BGC Annotate's own
 * record, which the run derives after reconciliation from the stamped GO rows of eggNOG-mapper and InterProScan; `GoTermsRecord` of `models.py`, data dictionary §8.Q). It informs nothing and holds no
 * gene. `utils/goTerms.ts` is its one reader. Absent for a report written before the card and for a dataset opened from a file written before it.
 */
export interface GoTermsRecord {
  method: string;
  rule_version: string;
  status: GoTermsStatus;
  reason: string | null;
  kind: GoInputKind;
  reference_set: GoReferenceSet;
  go_release: string | null;
  go_data_version: string | null;
  ontology_sha256: string | null;
  sources: string[];
  rows: GoRowCounts | null;
  genes: number | null;
  annotated_genes: number | null;
  parameters: GoTermsParameters;
  tests: GoGroupTest[];
  slim: GoSlimCounts | null;
}

/**
 * The types of BGC Mining detector (T443 part a, decision 56; data dictionary §3.A): `rule_hmm` antiSMASH,
 * `curated_homology` FunBGCeX, `learned` f-BGM, `promoter` CASSIS (`cassis.pl` and antiSMASH's `--cassis`) and `anchor`
 * icsbgc. CASSIS counts as a type for boundaries only: a tier folds `promoter` into `rule_hmm`
 * (`ConsolidatedSampleReport.metadata.gene_support.tier_fold`). Provisional values: the PI may revise them.
 */
export type DetectorType = 'rule_hmm' | 'curated_homology' | 'learned' | 'promoter' | 'anchor';

/**
 * One detector that put a gene inside one of its predictions (`GeneSupport.detectors`, T443 a; data dictionary §3.A2).
 * `detector_type` is `null` for a tool the support rule does not classify, which counts nowhere. `prediction_ids` are the
 * tool's `original_id`s that contain the gene (a CASSIS subregion of antiSMASH is `<region>:cassis:<anchor>`);
 * `membership` is `listed` (the tool names the gene) and/or `span` (the gene lies wholly inside the prediction's span).
 */
export interface GeneDetector {
  tool_name: string;
  detector_type?: DetectorType | null;
  prediction_ids: string[];
  membership: Array<'listed' | 'span'>;
}

/**
 * Which BGC Mining detectors put a gene inside one of their predictions, by type (`GeneFeature.detector_support`, T443 a;
 * data dictionary §3.A). A FunSuite heuristic over the tools' predictions (`method`) and a record only: the envelope, the
 * tier and `is_core` do not depend on it; since T443 b it also carries `in_core` / `core_basis`. `support_types` counts
 * `promoter`; `tier_types` is the same list with `promoter` folded into `rule_hmm`. Both are empty for a gene of the
 * envelope that no detector predicted (a gene that only overlaps its edge). A gene whose `detector_support` is
 * absent or `null` was not recorded (a report written before T443), which is not "no detector".
 */
export interface GeneSupport {
  method: MethodLabel;
  support_types: DetectorType[];
  tier_types: DetectorType[];
  detectors: GeneDetector[];
  /**
   * Whether the gene is in the core extent of its BGC (T443 b; data dictionary §2.C): recorded together with `core_basis`.
   * Absent or `null` is "not recorded" (a report written before part b), which is not "outside the core".
   */
  in_core?: boolean | null;
  /** Why the gene is in the core, in the order of `CORE_BASES`; `[]` for a gene outside it; absent or `null` is not recorded. */
  core_basis?: CoreBasis[] | null;
}

/**
 * Why a gene is in the core extent of its BGC (`GeneSupport.core_basis`, T443 b, board decisions 56 and 57): `detector_types`
 * (enough distinct detector types, counted as a tier counts them), `funbgcex_prediction` / `antismash_cassis` / `cassis_pl`
 * (inside the tightest prediction of that source that holds a backbone gene), `backbone_gene` (a detector calls it a core
 * gene), `gap_bridge` (between two core genes of one run). `ConsolidatedSampleReport.metadata.core_extent.bases` says what
 * each word means. Provisional values: the PI may revise the rule.
 */
export type CoreBasis = 'detector_types' | 'funbgcex_prediction' | 'antismash_cassis' | 'cassis_pl' | 'backbone_gene' | 'gap_bridge';

/** The sources a core is extended from, in the order they are tried (`metadata.core_extent.source_order`). */
export type CoreSource = 'funbgcex_prediction' | 'antismash_cassis' | 'cassis_pl';

/** The genes of a BGC a step reads (`funsuite chemical-structure --gene-scope`, T443 b): the core extent or the whole envelope. */
export type GeneScope = 'core' | 'envelope';

/**
 * The envelope of a BGC said as an extent (`ConsolidatedBGC.envelope`, T443 b; data dictionary §2.B): `max_start`, `max_end` and
 * the genes, with the gene count and whether the span touches a contig end (`null`: it starts after base 1 and the contig's
 * length is not known). Absent or `null` is "not recorded" (a report written before part b).
 */
export interface EnvelopeExtent {
  start: number;
  end: number;
  gene_count: number;
  contig_edge?: boolean | null;
}

/** One contiguous run of a core extent (`CoreExtent.runs`, T443 b; data dictionary §2.D). 1-based inclusive. */
export interface CoreRun {
  start: number;
  end: number;
  genes: string[];
  contig_edge?: boolean | null;
}

/**
 * The prediction that extended the core around one backbone gene (`CoreExtent.boundary_sources`, T443 b; data dictionary §2.E):
 * the tightest prediction of the first source that holds the gene; `method` is the label the tool gave the prediction.
 */
export interface CoreBoundarySource {
  backbone_gene: string;
  basis: CoreSource;
  tool_name: string;
  prediction_id: string;
  start: number;
  end: number;
  gene_count: number;
  candidates: number;
  method?: MethodLabel | null;
}

/**
 * The core extent of a BGC (`ConsolidatedBGC.core`, T443 b; data dictionary §2.C; `funsuite-heuristic:core-extent`): the genes its
 * detectors agree on, as one or more contiguous runs inside the envelope. `status` is `empty` (with a `reason`, no run and no
 * extent) when no gene met a rule: never the envelope. `starship_captain_genes` are the genes of the BGC starfish called
 * candidate captains, flagged and never excluded. Absent or `null` is "not recorded" (a report written before part b): a step
 * that asks for the core then reads the whole BGC.
 */
export interface CoreExtent {
  method: MethodLabel;
  rule_version: string;
  status: 'defined' | 'empty';
  reason?: string | null;
  start?: number | null;
  end?: number | null;
  gene_count: number;
  contig_edge?: boolean | null;
  runs: CoreRun[];
  backbone_genes: string[];
  boundary_sources: CoreBoundarySource[];
  starship_captain_genes: string[];
  notes: string[];
}

/**
 * `ConsolidatedSampleReport.metadata.core_extent` (T443 b; data dictionary §1.H): the rule every core followed. `rule_version`
 * is the rule and its constants (`1:k2g2b1`); `parameters` the constants of `TOOL_DEFAULTS["core_extent"]`; `source_order` the
 * sources a core is extended from; `bases` what each `core_basis` word means. Absent before part b. Not yet in `ReportMetadata`:
 * the first view that reads it adds the key there.
 */
export interface CoreExtentMetadata {
  rule_version: string;
  method: MethodLabel;
  parameters: Record<string, number | boolean>;
  source_order: CoreSource[];
  bases: Record<string, string>;
  rule: string;
}

/**
 * One f-BGM prediction kept as **evidence only** on a Gene Prediction sequence (`metadata.fbgm_evidence_only.records[]`, T641; data dictionary §1.Q): no other BGC Mining
 * detector overlapped it and it named no putative core enzyme, so the consolidation did not make it a BGC. Everything f-BGM wrote for the call is kept as it wrote it; `method`
 * and `rule_version` are the FunSuite rule that set it aside. 1-based inclusive. Not read by any view yet.
 */
export interface FbgmEvidenceOnly {
  tool_name: string;
  original_id: string;
  scaffold: string;
  start: number;
  end: number;
  genes: string[];
  pep_count?: number | null;
  confidence_score_mean?: number | null;
  confidence_score_max?: number | null;
  putative_core_enzyme: Record<string, string[]>;
  pfam_domains: Record<string, string[]>;
  raw_class: string;
  tool_method?: MethodLabel | null;
  run_dir?: string | null;
  method: MethodLabel;
  rule_version: string;
  reason: string;
}

/**
 * `ConsolidatedSampleReport.metadata.fbgm_evidence_only` (T641; data dictionary §1.P): the rule that keeps a lone f-BGM call with no core enzyme as evidence, not a BGC, on a Gene
 * Prediction input, and the calls it kept (`records` is empty when it set nothing aside). Written for every consolidation of a Gene Prediction input; absent for any other input and
 * for a report written before T641.
 */
export interface FbgmEvidenceOnlyMetadata {
  method: MethodLabel;
  rule_version: string;
  enabled: boolean;
  rule: string;
  records: FbgmEvidenceOnly[];
}

/** One protocluster of an antiSMASH region (`BgcAnchor.protoclusters`, T443 c; data dictionary §2.G). 1-based inclusive. */
export interface AntismashProtocluster {
  region: string;
  /** The key of the protocluster in its area (0-based): the number a candidate cluster lists. */
  index: number;
  product: string;
  category?: string | null;
  start: number;
  end: number;
  core_start: number;
  core_end: number;
}

/** One candidate cluster of an antiSMASH region (`BgcAnchor.candidates`): `chemical_hybrid`, `interleaved`, `neighbouring` or `single`. */
export interface AntismashCandidate {
  region: string;
  kind: string;
  protoclusters: number[];
  start: number;
  end: number;
}

/** A curated entry (MIBiG, by antiSMASH's KnownClusterBlast) that holds an anchor gene (`BgcAnchor.donors`). */
export interface AnchorDonor {
  region: string;
  accession: string;
  description?: string | null;
  similarity?: number | null;
  data_version?: string | null;
}

/** Why a core gene is an anchor: a scaffold-forming class, or a DMATS in a BGC whose core genes form no scaffold. */
export type AnchorBasis = 'scaffold' | 'sole_core';

/**
 * A scaffold-forming core gene of a BGC (`ConsolidatedBGC.anchors`, T443 c; data dictionary §2.G): the unit the split rule counts,
 * with the antiSMASH protoclusters, hybrid candidate clusters and curated entries that hold it.
 */
export interface BgcAnchor {
  locus_tag: string;
  basis: AnchorBasis;
  classes: string[];
  detectors: string[];
  protoclusters: AntismashProtocluster[];
  candidates: AntismashCandidate[];
  donors: AnchorDonor[];
}

/** What joins two anchors into one BGC (`SplitJoin.basis`, T443 c; data dictionary §1.K and §2.H). */
export type SplitJoinBasis =
  | 'protocluster'
  | 'hybrid_candidate'
  | 'donor'
  | 'adjacent'
  | 'interleaved'
  | 'spanning_prediction'
  | 'no_antismash_protocluster';

/** Two anchors the split rule kept in one BGC, and why. */
export interface SplitJoin {
  anchors: string[];
  basis: SplitJoinBasis;
  detail?: string | null;
}

/** Where one cut falls (`SplitDecision.cuts`): between two anchor groups, at the midpoint of the anchor genes. */
export interface SplitCut {
  left_anchor: string;
  right_anchor: string;
  index_distance: number;
  intervening_genes: number;
  cut_bp: number;
  left_gene: string;
  right_gene: string;
}

/** What the split rule decided for one consensus BGC that held two or more anchors (`metadata.split_rule.decisions`). */
export interface SplitDecision {
  /** The id the BGC has unsplit: `split_from` of its parts. */
  bgc: string;
  anchors: string[];
  groups: string[][];
  joins: SplitJoin[];
  cuts: SplitCut[];
  /** The ids of the BGCs it became; `[]` when it stays one BGC. */
  parts: string[];
  reason?: string | null;
}

/**
 * `ConsolidatedSampleReport.metadata.split_rule` (T443 c; data dictionary §1.K): the rule every BGC's split followed.
 * `rule_version` is the rule and its constants (`1:d2:hchemical_hybrid+interleaved:p-`); `parameters` the constants of
 * `TOOL_DEFAULTS["split_rule"]`; `decisions` one entry for every BGC that held two or more anchors. Absent before part c. Not yet
 * in `ReportMetadata`: a view that reads it adds the key there.
 */
export interface SplitRuleMetadata {
  rule_version: string;
  method: MethodLabel;
  parameters: Record<string, number | string[]>;
  rule: string;
  decisions: SplitDecision[];
}

/**
 * `ConsolidatedSampleReport.metadata.mibig_label_rule` (T479; data dictionary §1.L): the rule that decided which MIBiG hit may name
 * a BGC, with the numbers it ran with (`TOOL_DEFAULTS["bgc_annotate"]`, `mibig_label_*`). Absent in a report written before T479.
 */
export interface MibigLabelRuleMetadata {
  rule_version: string;
  method: MethodLabel;
  mibig_label_min_ref_genes: number;
  mibig_label_require_core_match: boolean;
  mibig_label_min_query_coverage: number;
  /** T503 (decision 61): what the query-coverage floor is read over: `core` (the genes of the BGC's core extent) or `envelope` (all its genes). */
  mibig_label_query_coverage_basis: 'core' | 'envelope';
  mibig_label_min_similarity_one_to_one: number;
  metrics_method: MethodLabel;
  one_to_one_method: MethodLabel;
}

/**
 * `ConsolidatedSampleReport.metadata.gene_support` (T443 a; data dictionary §1.G): the rule the genes' `detector_support`
 * followed. `detector_types` has one entry for every detector merged, `null` for a tool the rule does not classify;
 * `tier_fold` is `{ promoter: 'rule_hmm' }`; `membership` says what "inside a prediction" meant. Absent in a report written
 * before T443. Not yet in `ReportMetadata`: the first view that reads it adds the key there.
 */
export interface GeneSupportMetadata {
  rule_version: string;
  method: MethodLabel;
  detector_types: Record<string, DetectorType | null>;
  tier_fold: Record<string, DetectorType>;
  membership: string;
}

/**
 * The evidence tier of a BGC (`ConsolidatedBGC.consensus_tier`, T443 part d, board decisions 56 and 77; data dictionary §2): `multi_evidence`
 * (two or more detector types support the genes of its core, CASSIS folded into antiSMASH), `single_evidence` (one), `anchor_only` (every type an
 * anchor or a promoter one); a BGC exists only because a detector called it (T823), so every BGC has a tier. The words are
 * codes, shown as they are. A report written before part (d) holds the tool-count words `High`, `Medium` or `Low` instead (`LegacyTierWord`).
 */
export type EvidenceTier = 'multi_evidence' | 'single_evidence' | 'anchor_only';
/** The tool-count words of a report written before T443 part d (`High` from four tools, `Medium` from two, `Low` below); read as recorded. */
export type LegacyTierWord = 'High' | 'Medium' | 'Low';

/** Where a tier's detector types were read (`TierBasis.scope`): the core's genes, every gene of the BGC (an empty core) or the detectors of its predictions. */
export type TierScope = 'core' | 'envelope' | 'predictions';

/**
 * What a BGC's tier was read from (`ConsolidatedBGC.tier_basis`, T443 d; data dictionary §2.K). `support_types` counts `promoter`; `types` folds it into
 * `rule_hmm` and is what decides `multi_evidence`; `genes_per_type` says how many genes of the scope carry each of `types`. Absent or `null` is "not
 * recorded" (a report written before part d), never inferred from the genes.
 */
export interface TierBasis {
  method: MethodLabel;
  scope: TierScope;
  reason?: string | null;
  genes: number;
  support_types: DetectorType[];
  types: DetectorType[];
  genes_per_type: Record<string, number>;
}

/**
 * `ConsolidatedSampleReport.metadata.tier_rule` (T443 d; data dictionary §1.R): the rule every BGC's tier followed. `parameters` are the constants of
 * `TOOL_DEFAULTS["evidence_tier"]`; `tiers` says what each word means. Absent in a report written before part d. Not in `ReportMetadata`: the web
 * words the tiers from `utils/evidenceTier.ts`, which mirrors `tiers` and a test keeps the two equal.
 */
export interface TierRuleMetadata {
  rule_version: string;
  method: MethodLabel;
  parameters: { multi_evidence_min_types: number; anchor_only_types: DetectorType[] };
  tiers: Record<EvidenceTier, string>;
  tier_fold: Record<string, DetectorType>;
  rule: string;
}

/**
 * A consolidated gene. Its identity is the input file's (decision 34, T261): the locus tag, the `gene_name` and
 * `product` labels (identity, never evidence), the coordinates and the strand. No functional annotation of the
 * input file reaches it; BGC Annotate's `annotation` is the pipeline's own.
 */
export interface GeneFeature {
  locus_tag: string;
  gene_name?: string | null;
  product?: string | null;
  start: number;
  end: number;
  strand: number; // 1 or -1; 0, which the consolidation writes since T176, or any other value is "not recorded" (utils/geneStrand.ts, T165)
  /** The gene kind the BGC Mining tools record, antiSMASH's vocabulary: "biosynthetic", "biosynthetic-additional", "transport", "regulatory" or "other" (T353: the BGC Mining role reads it, never `product`). */
  function: string;
  is_core: boolean;
  is_tailoring?: boolean;
  /** What CoreFinder recorded about the gene (`corefinder_role`, `corefinder_function`); nothing of the input file. */
  annotations?: JsonObject;
  domains?: DomainFeature[];
  origins?: ToolEvidence[];
  /** Which BGC Mining detectors put the gene inside one of their predictions, by type (T443 a); absent or `null` is "not recorded" (a report written before it), not "no detector". */
  detector_support?: GeneSupport | null;
  /** BGC Annotate's summary of the gene (T263); null in the consolidated report, set by the server's merge. */
  annotation?: GeneAnnotation | null;
  /**
   * The flags Gene Prediction recorded on the gene (T783; `PredictedGene.flags`), for every gene of a Gene Prediction input, in a BGC or not. `[]` is "recorded, no flag"; absent or `null` is
   * "not recorded" (an input that did not come from Gene Prediction, or a report written before it), never "no flag". `weak_gene_model` is the flag the web draws (`utils/sequenceGenes.ts` `geneModelFlag`, the one reader).
   */
  gene_prediction_flags?: GenePredictionGeneFlag[] | null;
}

/**
 * A gene of a Gene Prediction sequence, or of a genome consolidated with `--every-gene` (`metadata.every_gene`), that no consolidated BGC lists (data dictionary §2.K, `ConsolidatedSampleReport.genes_outside_bgcs`): with
 * Gene Prediction BGC Annotate annotates every protein Gene Prediction kept, the genes of the BGCs and these, and so it does for a genome asked for every gene. It has the identity of a gene of a BGC (locus tag, the input's labels,
 * coordinates, strand) and the `scaffold` it lies on; `annotations` holds no CoreFinder label (CoreFinder reads the cluster GenBank of a BGC a detector called and never a whole sequence, T823), `function` /
 * `is_core` / `is_tailoring` the gene kind they give; `detector_support` and `origins` hold no detector. BGC Annotate's `annotation` (with `bgc_ids` `[]`) is set
 * by the server's merge.
 */
export interface OutsideBgcGene extends GeneFeature {
  scaffold: string;
}

/**
 * The nearest starfish candidate captain within `metadata.captain_max_distance_bp` of a BGC (default
 * 1000 bp, inclusive; a BGC with none within it has `nearest_captain: null`), on its own contig, and
 * the captain's orientation against the BGC's first gene (T77, T192). A FunSuite heuristic, never a
 * Starship link: no "linked" verdict, because a single-genome run gives no element extent.
 * `distance_bp` is 0 on overlap, else the gap between the two 1-based inclusive intervals; `bgc_side`
 * is relative to the captain's strand (`3prime` is downstream, where starfish expects cargo if an
 * element existed).
 *
 * The BGC's FIRST gene is the one the captain meets first walking from the captain into the BGC: the
 * consolidated gene nearest the captain (ties to the lower start, then the locus tag; the captain's own
 * gene never counts). `strand_relation` is `same` / `opposite` from the recorded strands and
 * `undetermined` when the BGC has no gene record or the first gene's strand is not recorded. A record
 * written before T192 has none of the four orientation fields; and since the backend writes a captain
 * strand of 1 or -1 in every record it produces now, `captain_strand` null or absent tells such a
 * record (the orientation is NOT RECORDED) from one whose orientation is `undetermined`.
 */
export interface CaptainProximity {
  gene_id: string;
  captain_family?: string | null;
  contig: string;
  distance_bp: number;
  bgc_side: 'overlaps' | '3prime' | '5prime';
  /** The captain's own strand (1 or -1); null or absent only in a record written before T192. */
  captain_strand?: 1 | -1 | null;
  /** Locus tag of the BGC's first gene as this captain meets it; null when the BGC has no gene record. */
  first_gene_id?: string | null;
  /** That gene's strand (1 or -1); null when there is no first gene or its strand is not recorded. */
  first_gene_strand?: 1 | -1 | null;
  /** Absent only in a record written before T192. */
  strand_relation?: 'same' | 'opposite' | 'undetermined';
  /** Always `funsuite-heuristic:captain-proximity`. */
  method: MethodLabel;
}

/**
 * The mobilome fields are `nearest_captain` and `captains` (data dictionary §4): a distance to a candidate
 * captain, not a Starship link. A Starship element call needs at least two genomes, so a
 * single-genome run delimits no element and the type has no field for one (T127). A report
 * written before T127 still carries five constant element keys; they are ignored, never read.
 *
 * `captains` (T632, board decision 74) is the distance, side and orientation to the BGC of EVERY starfish captain on its contig, in coordinate
 * order, whatever its distance (`nearest_captain` is the filter: the nearest one within `metadata.captain_max_distance_bp`, and the same record
 * as one entry of the list). `[]` is "recorded: no captain on this contig"; absent or `null` is "not recorded" (a report written before T632):
 * the browser computes none of it, so a captain that is not the nearest has no distance in such a report.
 */
export interface MobilomeContext {
  nearest_captain?: CaptainProximity | null;
  captains?: CaptainProximity[] | null;
}

/**
 * Where a reference gene's place comes from (`CuratedSyntenyPair.position_basis`, T599; `CURATED_POSITION_BASES` of `models.py`): the entry's own GenBank
 * record (`genbank`), the KnownClusterBlast database, whose frame rebases each reference cluster to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211) (`kcb_data`), or no place
 * at all, only the gene's order in the entry (`proteins_csv_order`: FunBGCs entries FBGC00801 onward, which have no GenBank record; `mibig_protein_order`, T615: a MIBiG
 * 5.0rc1 entry's proteins in the order the pinned `refhits` MIBiG database lists them, used where the curated MIBiG table has no positions for the entry; since T625 a MIBiG entry with positions gives `kcb_data` pairs).
 */
export type CuratedPositionBasis = 'genbank' | 'proteins_csv_order' | 'kcb_data' | 'mibig_protein_order';

/**
 * One pair of a curated match: a gene of the BGC and the reference gene it matches (T599, `funsuite-curated-synteny-pair/1`; `CuratedSyntenyPair` of
 * `models.py`, data dictionary §5.B). FunBGCs rows (`funbgcs_entry_similarity`, `qualifiers.pairs`) write every field they know; a KnownClusterBlast pair
 * (`MibigHit.synteny_genes`) keeps the fields it was stored with and reads as a pair of this shape with `position_basis` `kcb_data` (`mibigPairs()` of
 * `utils/syntenyPairs`, the one reader). `identity`, `q_coverage` and `t_coverage` are percents (0 to 100). `target_start` / `target_end` (1-based inclusive) and
 * `target_strand` are `null` where the entry has no place for the gene (`proteins_csv_order`: only `target_order` is known).
 */
export interface CuratedSyntenyPair {
  source_locus: string;
  target_locus: string;
  target_name?: string | null;
  identity?: number | null;
  target_start?: number | null;
  target_end?: number | null;
  target_strand?: 1 | -1 | null;
  position_basis?: CuratedPositionBasis | null;
  /** The reference gene's 1-based place in its entry (FunBGCs). */
  target_order?: number | null;
  /** The reference gene's symbol (FunBGCs, the GenBank record's `/gene`). */
  target_gene?: string | null;
  /** The reference database's own id of the gene (FunBGCs: `PROT######`). */
  target_id?: string | null;
  target_ncbi_protein_id?: string | null;
  /** The BGC gene's 1-based place in the BGC and its coordinates on the scaffold (FunBGCs rows). */
  query_index?: number | null;
  query_start?: number | null;
  query_end?: number | null;
  query_strand?: 1 | -1 | 0 | null;
  q_coverage?: number | null;
  t_coverage?: number | null;
  bitscore?: number | null;
}

/**
 * How well a curated match's pairs keep the gene order of the BGC (T599, `funsuite-heuristic:curated-collinearity`; `CuratedCollinearity` of `models.py`,
 * data dictionary §5.C): written on `MibigHit.collinearity` (BGC Mining) and on `qualifiers.collinearity` of a FunBGCs row (BGC Annotate). The order metrics are
 * `null` under `min_pairs` positioned pairs, with `reason`; `query_extra_genes` needs no reference place. Similarity of gene order, never a claim of orthology.
 */
export interface CuratedCollinearity {
  method: MethodLabel;
  rule_version: string;
  min_pairs: number;
  pairs: number;
  pairs_positioned: number;
  reference_order_basis?: 'target_start' | 'target_order' | null;
  /** Tau-b of the BGC's gene order against the reference's, -1 to 1; its absolute value is what tells an orthologous cluster from scattered best hits. */
  kendall_tau?: number | null;
  kendall_tau_abs?: number | null;
  /** `reverse`: the whole reference lies the other way round (stored on the other strand). */
  reference_direction?: 'same' | 'reverse' | null;
  inversions?: number | null;
  collinear_blocks?: number | null;
  largest_block_pairs?: number | null;
  block_sizes?: number[] | null;
  query_extra_genes?: number | null;
  query_span_genes?: number | null;
  reason?: string | null;
}

/**
 * FunBGCeX's own "Similar BGC" of a BGC (`ConsolidatedBGC.funbgcs_similar_bgc`, T134): an entry of
 * the FunBGCs database FunBGCeX ships (`FBGC#####` for a cluster, `FPROT#####` for a protein), the
 * three `allBGCs.csv` columns `Similar BGC`, `Metabolite from similar BGC` and `Similarity score`.
 * It is NOT a MIBiG hit: `mibig_top_hit` never holds it. Read it through `funbgcsEntryOf()` from
 * `utils/funbgcs`, which also finds it in a report written before T134.
 */
export interface FunbgcsSimilarBgc {
  accession: string;
  description: string;
  /** FunBGCeX's `Similarity score`: average identity x (genes hit / genes of the entry). */
  similarity?: number | null;
  /** `upstream:funbgcex@<version>`. */
  method?: MethodLabel | null;
}

/**
 * One CASSIS prediction of a cluster's borders around one anchor gene (`ConsolidatedBGC.cassis_boundary_evidence`,
 * T259). Two implementations write it, told apart by `method`: antiSMASH's own CASSIS (`--cassis`,
 * `upstream:antismash-cassis@<antiSMASH version>`) and the standalone `cassis.pl` (`upstream:cassis@<clone commit>`).
 * Boundary evidence, not a tool prediction: it adds no BGC, no tool to the tier and moves no border. Nothing is
 * chosen: where two predictions delimit one anchor, both are listed. Coordinates are 1-based inclusive.
 */
export interface CassisBoundaryEvidence {
  /** Locus tag of the anchor gene. */
  anchor: string;
  start: number;
  end: number;
  /** Outer gene of each border (antiSMASH `gene_left` / `gene_right`, `cassis.pl` `<first>` / `<last>`). */
  first_gene: string;
  last_gene: string;
  method: MethodLabel;
  /** `tool_name` and `original_id` of the tool prediction it came with (an antiSMASH region, or the CASSIS cluster). */
  source_tool: 'antiSMASH_8' | 'CASSIS';
  source_id: string;
  /** antiSMASH only: kept as a subregion of its region (true) or dropped by its containment filter (false); null for cassis.pl. */
  in_antismash_region?: boolean | null;
  /** What the tool wrote beyond these fields, unchanged (antiSMASH's qualifiers and location; cassis.pl's promoters and motifs). */
  metadata?: JsonObject;
}

/**
 * A MIBiG reference-cluster hit (data dictionary §5): antiSMASH's KnownClusterBlast record or the
 * same algorithm run by FunSuite's DIAMOND search. Since T134 the accession is always a MIBiG one;
 * a report written before it may hold FunBGCeX's `FBGC#####` here, which `mibigHitOf()` from
 * `utils/funbgcs` leaves out.
 */
export interface MibigHit {
  accession: string;
  description: string;
  /** KnownClusterBlast reference cluster label (`c1`). */
  cluster_label?: string;
  /**
   * KnownClusterBlast similarity, `int(100 * reference genes hit / reference genes)`:
   * antiSMASH's own value (`method: upstream:antiSMASH@<version>`) or the same algorithm
   * run by `mibig_blast.py` (`upstream:antismash-kcb-algorithm@8.0.4`). Read it through
   * `mibigHitScore()` from `utils/mibigScore`.
   */
  similarity?: number; // 0 - 100 percentage
  compound?: string;
  /**
   * KnownClusterBlast score parts (antiSMASH `Score`): `score = hits + core_bonus +
   * core_gene_hits + synteny_score`, the ranking key together with `blast_score`.
   */
  score?: number;
  /** Query genes with a hit in the reference cluster. */
  hits?: number;
  /** Query core genes among `hits`. */
  core_gene_hits?: number;
  /** 3 when any core gene hits, else 0. */
  core_bonus?: number;
  /** Conserved-synteny gene pairs, doubled when a core gene is involved. */
  synteny_score?: number;
  /** Cumulative DIAMOND bit score of the scored pairs. */
  blast_score?: number;
  /** KnownClusterBlast database version (`4.0`). */
  data_version?: string | null;
  /**
   * The query/reference gene pairs KnownClusterBlast scored, in scoring order, with percent identity.
   * The reference gene's position is upstream's own (T164): antiSMASH's `pairings[].subject.start/end/strand`
   * or the `start-end|strand` of the DIAMOND subject id. A report written before T164 has no
   * `target_*` field and the synteny tab then draws a ladder of pairs, not to scale; a pair for which
   * upstream gave none holds `null`. Read the position through `referencePosition()` from
   * `utils/syntenyPairs`, which accepts only a complete, 1-based position.
   */
  synteny_genes?: Array<{
    source_locus: string;
    target_locus: string;
    identity: number; // 0 - 100
    /**
     * First base of the reference gene, 1-based inclusive, in the REFERENCE CLUSTER's own frame: the
     * KnownClusterBlast database rebases each reference cluster to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211)
     * (verified against the MIBiG GenBank of BGC0002162.3). Not a MIBiG record coordinate, and not
     * comparable with the query gene's position on the scaffold.
     */
    target_start?: number | null;
    /** Last base of the reference gene, 1-based inclusive, same frame as `target_start`. */
    target_end?: number | null;
    /** Strand of the reference gene: `1` or `-1` (upstream's `"+"` / `"-"`, converted once by the producers). */
    target_strand?: number | null;
  }>;
  method?: MethodLabel | null;
  /**
   * T479 (decisions 56 and 58; data dictionary §5): the reference cluster's gene count (`len(tags)`), and what the consolidation
   * records beside antiSMASH's unchanged `similarity` and `score` for each tool prediction's rank-1 hit and the BGC's top hit:
   * the coverage metrics (`funsuite-heuristic:kcb-coverage`), the one-to-one similarity (`funsuite-heuristic:mibig-one-to-one`) and
   * whether the hit may name the BGC (`funsuite-heuristic:mibig-label-eligibility`). Absent from a report written before T479;
   * then nothing is inferred. Read in ONE place, `utils/knownCluster.ts` (T503).
   *
   * T503 (board decision 61): the query-coverage floor is read over the genes of the BGC's core extent (`query_coverage_basis` `core`),
   * so a hit records both counts, the envelope's (`query_genes_hit` of `query_genes_in_bgc`) and the core's (`query_genes_hit_in_core`
   * of `query_genes_in_core`); `query_genes_in_core` is `null` for a BGC whose report records no core or an empty one, which makes the
   * hit not assessable (`label_eligible` `null`), never judged on the envelope.
   */
  ref_genes_total?: number | null;
  ref_genes_hit?: number;
  ref_genes_matched?: number;
  similarity_one_to_one?: number | null;
  overcount?: number | null;
  query_genes_hit?: number;
  query_genes_in_bgc?: number | null;
  query_gene_coverage?: number | null;
  query_genes_hit_in_core?: number | null;
  query_genes_in_core?: number | null;
  query_gene_coverage_core?: number | null;
  query_coverage_basis?: 'core' | 'envelope';
  core_gene_hit?: boolean | null;
  pairs_outside_bgc?: number;
  /** `true` or `'borderline'` (exactly at the one-to-one floor): the hit may name the BGC; `false`: it may not; `null`: not assessable. */
  label_eligible?: boolean | 'borderline' | null;
  label_reason?: string;
  label_failed?: string[];
  label_flags?: string[];
  label_detail?: string;
  /** `curated_match` | `weak_similarity`; never a claim that a BGC is novel. */
  known_cluster?: 'curated_match' | 'weak_similarity' | null;
  /**
   * T599 (data dictionary §5.C): how well this hit's one-to-one matched pairs keep the BGC's gene order (`funsuite-heuristic:curated-collinearity`), written
   * by the consolidation beside the metrics above. Absent from a report written before T599: "not recorded", never inferred. Read through
   * `utils/syntenyPairs` (`collinearityView`), the one reader.
   */
  collinearity?: CuratedCollinearity;
  derived_by?: { coverage: string; one_to_one: string; eligibility: string; collinearity?: string };
  /**
   * Legacy, written before T41 by the retired FunSuite gene-overlap heuristic
   * (`method: funsuite-heuristic:mibig-synteny`); no longer produced. Never a
   * KnownClusterBlast similarity: `mibigHitScore()` keeps the two apart.
   */
  funsuite_synteny_score?: number; // 0 - 100 percentage
  /** Legacy (pre-T41) FunSuite heuristic fields; no longer produced. */
  funsuite_jaccard_score?: number;
  funsuite_ranking_score?: number;
  query_coverage?: number;
  reference_coverage?: number;
  matched_genes_count?: number;
  matched_mibig_count?: number;
  total_query_genes?: number;
  total_mibig_genes?: number;
}

export interface AlternativeSubstrate {
  substrate: string;
  confidence?: number;
  probability?: number;
}

// One predictor's call on a catalytic domain (T227, decision D17): `ADomainFeature.predictor_calls` lists every
// predictor that called the domain, the headline's included (`tool` / `method` on the domain stay its single producer).
// `confidence` is as the predictor gave it (null for MASPR's ranking; antiSMASH's constant 1.0 and the Stachelhaus-NN
// similarity are not probabilities); `rank` 1 is the call that became the headline `predicted_substrate`.
// One substrate a predictor ranked below its call (T243): `PredictorCall.alternatives`. `confidence` is the predictor's
// own number (the same quantity as the call's, named by its `score_kind`); `rank` is its place in that ranking (from 2).
export interface PredictorAlternative {
  substrate: string;
  confidence?: number | null;
  rank: number;
}

// `score_type` (T453, board decision 56) says what `confidence` is, on EVERY call a run makes: `none` (antiSMASH's constant 1.0,
// MASPR's ranking), `match_rank` (the Stachelhaus-NN similarity), `vote_fraction` (PARAS: the share of its 1000 trees that vote for
// the substrate; monotone, not a calibrated probability) or `interaction_probability` (PARASECT). Two types are never compared.
// `score_kind` is the name T243 gave PARAS's `vote_fraction` / `interaction_probability`: a report written before T453 carries it and
// no `score_type` (the server reads it into `score_type`; a file opened as it is carries `score_kind`, which `utils/structureRoute.ts` reads
// from the raw call: the field is not declared here, `models.py` has no such field). `implausible_for_taxon` (T453) is a
// review marker, never a veto: true when only entries of other taxa name the substrate in the fungal reference, false when a
// fungal entry does, null/absent when the reference names it nowhere. `alternatives` (T243) exists only on the call of a predictor
// that records them (PARAS / PARASECT; since T453 those with a vote fraction of 0.05 or more, at most 3). All absent in a report
// written before them.
export interface PredictorCall {
  tool: string;
  method?: MethodLabel | null;
  substrate: string;
  confidence?: number | null;
  rank: number;
  score_type?: string | null;
  implausible_for_taxon?: boolean | null;
  alternatives?: PredictorAlternative[];
  /** T765, T774: how a PARAS / PARASECT or MASPR call was joined to its domain when not by the domain's residues:
   * `funsuite-heuristic:paras-single-a-domain-join` or `funsuite-heuristic:maspr-single-a-domain-join` (the protein holds exactly one A domain
   * for the predictor and for Chemical Structure, and the domain's source wrote no sequence for it). Absent from every other call and from a
   * report written before it. */
  join_method?: MethodLabel | null;
}

// One substrate an A domain's selection names (T453): `ADomainFeature.substrate_called` or `substrate_drawn`. `rank` is the call's
// place in the order the selection applied (null for the substrate antiSMASH's region file gave RAIChU); `raichu_substrate` is what
// RAIChU is told for it, null when it cannot draw it at that module.
export interface SubstrateChoice {
  substrate: string;
  tool: string;
  method?: MethodLabel | null;
  confidence?: number | null;
  score_type?: string | null;
  rank?: number | null;
  raichu_substrate?: string | null;
  implausible_for_taxon?: boolean | null;
}

// Why an A domain's structure uses the substrate it does (T453, `ADomainFeature.selection_basis`): `called_rule` and `drawn_rule` are
// the rule's codes, `order` the tools in the order applied, `floor` / `version` the provisional PARAS vote-fraction floor and the rule's
// version, `reason` the sentence the Chemical Structure step built from the calls, `warnings` the codes of what a reader must look at.
export interface SubstrateSelectionBasis {
  called_rule: string;
  drawn_rule: string;
  order: string[];
  floor?: number | null;
  version: string;
  paras_vote_fraction?: number | null;
  reason: string;
  warnings: string[];
  method: MethodLabel;
}

export interface ADomainFeature {
  domain_id: string;
  locus_tag: string;
  domain_type: 'A' | 'AT' | string;
  gene_name?: string | null;
  start: number; // 1-based inclusive, on the scaffold (T150); a report written before T150 may hold region-relative numbers
  end: number; // as start
  strand: number; // 1 or -1; 0 = not recorded (T176, T183): never read as forward, and the default of a record with none
  sequence?: string | null;
  predicted_substrate?: string | null;
  confidence?: number | null;
  signature_code?: string | null;
  alternative_substrates?: AlternativeSubstrate[];
  tool: string;
  method?: MethodLabel | null;
  /** Every predictor that called the domain (T227); empty in a report written before it. */
  predictor_calls?: PredictorCall[];
  /** T453: the call the selection prefers among every call, the substrate RAIChU used in the assembled structure (absent when none was drawn) and why. Absent from an AT domain and from a report written before T453. */
  substrate_called?: SubstrateChoice | null;
  substrate_drawn?: SubstrateChoice | null;
  selection_basis?: SubstrateSelectionBasis | null;
  metadata?: JsonObject;
}

/** Provenance of one assembly-line module's substrate (`raichu_details.modules`). */
export interface RaichuModuleProvenance {
  module_index?: number;
  /** "NRPS" or "PKS". */
  module_type?: string;
  gene?: string | null;
  domain_id?: string | null;
  /** The substrate as the producing predictor spelled it, or null when none called it. */
  predicted_substrate?: string | null;
  /** The RAIChU substrate name, or RAIChU's own "**Unknown**" / "WILDCARD" sentinel. */
  raichu_substrate?: string;
  /**
   * "antismash-region-gbk" (RAIChU's own parse of the region file),
   * "chemical-structure-domain-call" (a Chemical Structure producer called a substrate RAIChU knows),
   * "chemical-structure-first-drawable-call" (T238, decision D19: the domain's top call is one RAIChU has no
   * substrate for and the module took the first call that it has one for; `top_call` names the call
   * set aside, `selection_method` the rule, `selection_reason` why),
   * "unmapped-domain-call" (a producer called something RAIChU has no substrate for and no other call
   * can be drawn; the call and its producer are kept, the module is drawn with the sentinel) or
   * "not_computed" (nothing called it).
   */
  substrate_source?: string;
  substrate_tool?: string | null;
  substrate_method?: MethodLabel | null;
  /** `funsuite-heuristic:first-drawable-call` on a module whose `substrate_source` is "chemical-structure-first-drawable-call" (FunSuite's choice of the call; the SMILES stays RAIChU's). */
  selection_method?: MethodLabel;
  /** The rank, in `predictor_calls`, of the call that module took (a "chemical-structure-first-drawable-call" module only). */
  selection_rank?: number;
  /** The call that module did NOT take: the domain's top call, which RAIChU cannot draw ("chemical-structure-first-drawable-call" only). */
  top_call?: { substrate: string; tool: string; method?: MethodLabel | null; confidence?: number | null };
  /** In words: which top call was set aside, why, and which call was used instead ("chemical-structure-first-drawable-call" only). */
  selection_reason?: string;
  /** Reduction domains antiSMASH annotated in this module, or null when it has none. */
  reduction_domains?: string[] | null;
  /** Release domains (TE/TD) antiSMASH annotated in this module, or null; none is injected. */
  termination_domains?: string[] | null;
}

// The precise words of `StructureCompleteness.status` (T454): no wildcard atom / at least one.
export type WildcardStatus = 'no_wildcards' | 'has_wildcards';

// What a predicted structure is (T454, board decision 56 Q9.2): a `core_scaffold` is the product of the scaffold-forming enzymes alone, with no tailoring reaction modelled (RAIChU performs
// only the reactions it is given and FunSuite declares none), a `tailored_product` one whose tailoring was modelled (no FunSuite version writes it). `utils/structureCompleteness.ts` is the one reader.
export type StructureScope = 'core_scaffold' | 'tailored_product';

/**
 * The genes the Chemical Structure step read to make a BGC's structure: its record's `metadata.gene_scope` (T443 b), carried by Chemical Classification and Bioactivity & Properties
 * (T470, board decision 84, option B). `requested` is what Chemical Structure was asked to read, `used` what it read, `genes` how many genes of the BGC, `core_rule_version` the rule that made
 * the core it read (null for the envelope), `core_status` `defined` or `empty` for a core read, `reason` why `used` is not `requested` or why the core is empty. It describes the SMILES only:
 * BGC-MAC and CHAMOIS read the envelope's region GenBank whatever it says. No component reads it yet.
 */
export interface StructureGeneScope {
  requested: GeneScope;
  used: GeneScope;
  genes: number;
  core_rule_version?: string | null;
  core_status?: 'defined' | 'empty' | null;
  reason?: string | null;
}

// FunSuite's own check of whether a predicted SMILES is a whole molecule (T113, decision 19).
// RAIChU draws a wildcard (dummy) atom, `[*]`, for a module no predictor called, so the SMILES of
// such a BGC is a fragment, not a compound. `status` is `partial` when the SMILES has at least one
// atom of atomic number 0 (counted on the parsed structure by `toolkit`, never by searching the
// string for `*`), else `complete`. The flag is FunSuite's, not RAIChU's (`method` is
// `funsuite-heuristic:wildcard-atom`); `unassigned_modules` holds the `module_index` of the
// `raichu_details.modules` whose substrate stayed a sentinel (empty when a consumer that sees only
// the SMILES set the flag). A partial structure stays visible, but no scorer or service is run on
// it; each record says so in `metadata.withheld[<consumer>]` (`utils/structureCompleteness.ts`).
// Absent on a BGC without a SMILES and on reports older than T113: their values are shown as
// written, and nothing here is recomputed.
//
// `complete` says ONLY that the SMILES has no wildcard atom, never that it is the whole natural product (T454, decision 56 Q9.2): `wildcard_status` is `status` in the precise word
// (`no_wildcards` / `has_wildcards`), and what the structure is lives in `structure_scope`. A flag written before T454 has no `wildcard_status`: the server fills it from `status`, a file
// opened from disk does not have it, and `utils/structureCompleteness.ts` reads either.
export interface StructureCompleteness {
  status: 'complete' | 'partial';
  wildcard_status?: WildcardStatus | null;
  wildcard_atoms: number;
  reason?: string | null;
  unassigned_modules?: number[];
  toolkit: string;
  method: MethodLabel;
}

// One problem the Chemical Structure step recorded instead of logging it at DEBUG (T115): `metadata.chemical_structure_warnings` of a
// Chemical Structure prediction lists the ones that concern that BGC (the report's own `metadata.chemical_structure_warnings`
// lists every one once). `stage` names what failed: antismash-gbk, antismash-json, antismash-dir,
// region-domains, raichu-region, raichu-structure, raichu-cyclic, raichu-svg, ripp-hunter,
// ripp-structure, ripp-svg, routing-evidence (T227), routing or routing-mapping (T228). `bgc_id` is null in the report's list for a problem of a sample-wide
// file; `file` is the file it is about, when there is one. Absent on BGCs without a problem and on
// reports older than T115 (their `raichu_details.error` / `region_parse_error` are still shown).
export interface ChemicalStructureWarning {
  stage: string;
  bgc_id?: string | null;
  file?: string | null;
  message: string;
}

// One tool's raw class that names an iterative fungal PKS (T204): why a cluster whose consolidated class is `PKS` (the
// ontology folds HR-PKS, NR-PKS and T1PKS into it) has no structure. Since T233 it is derived from the route evidence
// (the structure route sends an iterative PKS to B_HOMOLOGY; the T204 gate is retired). One entry per tool prediction
// that named an iterative PKS to a routed core, in `TierAStructurePrediction.metadata.iterative_pks_evidence`
// (`IterativePksEvidence` in `models.py`). `raw_class` is the tool's string unchanged (FunBGCeX:
// "HR-PKS, TC (Pyr4), PT (UbiA)"); `iterative_pks_classes` are the labels of it read as iterative ("HR-PKS" / "NR-PKS" /
// "PR-PKS"), FunSuite's reading (`metadata.gate_rule`: funsuite-heuristic:structure-routing).
export interface IterativePksEvidence {
  tool_name: string;
  original_id: string;
  raw_class: string;
  iterative_pks_classes: string[];
}

// The routing evidence of one core protein of a BGC (T227): `TierAStructurePrediction.cores`. A core is a protein that
// at least one routing tool nominated (antiSMASH, FunBGCeX, f-BGM; the union rule). Everything is read from the files
// The BGC Mining step wrote, by the Chemical Structure step when it starts; it is evidence only and no route, class or gate reads it yet. `source_labels`,
// `domain_architecture`, `modules`, `ks_subtype`, `contig_edge` and `integrity.checks` are the tools' words; the module
// counts, `has_sat`, `has_pt`, `release_domain` and `integrity.flag` are FunSuite's reading of them (`method`).
// A source that is not there leaves its fields empty: `region_file` / `contig_edge` are null for a BGC with no antiSMASH
// region, a module count is null for a source that did not see the protein. Since T236 the Chemical Structure tab lists the cores with their route
// and reasons; a component receives a view from `utils/structureRoute.ts` (`coreEvidence()`), never these fields.
export interface CoreSourceLabel {
  /** `antiSMASH`, `FunBGCeX` or `f-BGM`. */
  tool: string;
  /** The tool's own word: antiSMASH's rule that nominated the protein, one FunBGCeX class, one f-BGM family. */
  label: string;
  /** The tool's id of the prediction the label came from (`region004`, `BGC7`, `BGC_1`). */
  original_id?: string | null;
}

export interface CoreDomain {
  /** `antiSMASH` (an NRPS/PKS `aSDomain`, scaffold coordinates) or `FunBGCeX` (one token of the domain order). */
  source: string;
  name: string;
  /** 1-based inclusive on the scaffold; null for a FunBGCeX token (the order only). */
  start?: number | null;
  end?: number | null;
  /** 1 or -1; 0 = not recorded; null for a FunBGCeX token. */
  strand?: number | null;
  /** antiSMASH's `domain_subtypes`, e.g. `Iterative-KS`. */
  subtype?: string | null;
  domain_id?: string | null;
}

export interface CoreModule {
  /** antiSMASH's: `nrps`, `pks` or `unknown`. */
  type: string;
  /** true = `complete`, false = `incomplete`, null = neither flag. */
  complete?: boolean | null;
  starter: boolean;
  final: boolean;
  iterative: boolean;
  /** The domain names in protein order. */
  domains: string[];
  locus_tags: string[];
  start: number;
  end: number;
  strand: number;
}

export interface CoreModuleCounts {
  /** A-T modules by antiSMASH's `aSModule`; null when antiSMASH did not see the protein. */
  antismash?: number | null;
  /** A-T modules by FunBGCeX's adjacent `A`, `T` tokens; null without a domain order. */
  funbgcex?: number | null;
  /** null unless both counts exist. */
  agree?: boolean | null;
}

export interface CoreIntegrityCheck {
  domain_id: string;
  domain?: string | null;
  /** antiSMASH's own sentences, unchanged. */
  findings: string[];
}

export interface CoreIntegrity {
  flag: 'passed' | 'failed' | 'not_assessed';
  checks: CoreIntegrityCheck[];
}

// The six structure routes (T228, `docs/chemical_structure_routing.md` section 3): what the Chemical Structure step does with a core enzyme and,
// rolled up, with a BGC. The interface says them in plain words (Assembled, Partial, Homology analog, Class only,
// Needs review, Skipped; T231); the code values are fixed and never printed. Since T233 the route drives the engines and
// `tractability_tier` is its derived alias. Every page reads the route through `utils/structureRoute.ts` and nowhere else, and
// the alias only for a report written before the routing (no `structure_route`).
export type StructureRoute = 'A_ASSEMBLE' | 'A_PARTIAL' | 'B_HOMOLOGY' | 'B_CLASS' | 'REVIEW' | 'SKIP';

// One reason behind a route (T228): `code` is the reason code (it may carry a detail after a colon, e.g.
// `iterative_nrps_signature:funbgcs:FBGC00374`), `gate` the gate it comes from (G1 to G6) or null, `core` the locus tag
// it is about (null: the locus, or the NRPS assembly line as a whole), `message` the sentence a reader sees.
export interface RouteReason {
  code: string;
  gate?: string | null;
  core?: string | null;
  message: string;
}

// One route a core adds to the locus (T228): usually one (its class and that class's route); two for a protein with two
// classes or for a fused PKS-NRPS (its PKS part B_HOMOLOGY, its NRPS module an `nrps_module` A_PARTIAL contribution).
// `scaffold_forming` false (DMATS, a tailoring prenyltransferase, a prenyl diphosphate synthase, a primary-metabolism rule):
// left out of the roll-up while a scaffold-forming core exists.
export interface RouteContribution {
  canonical_class: string;
  structure_route: StructureRoute;
  part: 'protein' | 'nrps_module';
  scaffold_forming: boolean;
}

// Which table and parameters routed a Chemical Structure report (`ChemicalStructureReport.routing`, T228): the sha256 of the mapping and of
// the iterative-NRPS lists, the approved file they come from, and the two constants of `TOOL_DEFAULTS["structure_routing"]`.
export interface RoutingProvenance {
  mapping_sha256: string;
  iterative_list_sha256: string;
  mapping_source: string;
  min_at_modules: number;
  assembly_cap: number;
  /** `funsuite-heuristic:structure-routing`. */
  method: MethodLabel;
}

export interface CoreEvidence {
  locus_tag: string;
  /** The consolidated gene's, 1-based inclusive. */
  start: number;
  end: number;
  /** 1 or -1; 0 = not recorded, never forward. */
  strand: number;
  source_labels: CoreSourceLabel[];
  domain_architecture: CoreDomain[];
  modules: CoreModule[];
  module_counts: CoreModuleCounts;
  ks_subtype?: string | null;
  has_sat?: boolean | null;
  has_pt?: boolean | null;
  release_domain?: string | null;
  integrity: CoreIntegrity;
  contig_edge?: boolean | null;
  /** The region GenBank's file name; null when the BGC has no antiSMASH region. */
  region_file?: string | null;
  /** `funsuite-heuristic:core-evidence`. */
  method?: MethodLabel | null;
  /** The class that decided the core's route (T228); null for a siderophore-enzyme component (no route) and in a report written before it. */
  canonical_class?: string | null;
  /** The core's route: the worst of its scaffold-forming `contributions` (T228); null = no route (a component, or an older report). */
  structure_route?: StructureRoute | null;
  route_reasons?: RouteReason[];
  contributions?: RouteContribution[];
  /** Gate G3 for an NRPS core: `signature` (a curated iterative NRPS or the NRP-metallophore label) or `unknown` (no match); null = not an NRPS core. */
  iterative_risk?: 'unknown' | 'signature' | null;
  /** Always false: no tailoring reaction is declared. */
  tailoring_modelled?: boolean;
  /** `funsuite-heuristic:structure-routing`. */
  route_method?: MethodLabel | null;
}

// The closest characterised cluster of a BGC, by name only (`TierAStructurePrediction.analog_hit`, T229, decision D4): a
// reference accession, its compound name and the tool's similarity, never a structure (`structure` is always null: no pipeline
// step reads a MIBiG structure (the compound table of `funsuite setup --tools curated_bgc`, T597, holds them and nothing reads it yet) and FunBGCs holds none). `source` is told by the accession, not by the field the entry
// was stored in (a report written before T134 keeps a FunBGCs entry in `mibig_top_hit`). `similarity_basis` says which
// number `similarity` is: the two sources' numbers are not comparable; null when there is no number. `scope` is `cluster`
// (neither source is per core enzyme). Recorded for every route that has a hit; the Chemical Structure tab shows it by name, with no structure
// (T236, `analogHits()` in `utils/structureRoute.ts`).
export interface AnalogHit {
  source: 'mibig_knownclusterblast' | 'funbgcex_similar_bgc';
  /** As stored: a MIBiG accession keeps its version (`BGC0002162.3`); a FunBGCs id is `FBGC#####` / `FPROT#####`. */
  accession: string;
  /** The compound / metabolite name. */
  name: string;
  /** The MIBiG class KnownClusterBlast writes; null for a FunBGCs entry. */
  cluster_type?: string | null;
  similarity?: number | null;
  similarity_basis?: 'knownclusterblast_cluster_similarity' | 'funbgcex_similarity_score' | null;
  scope: 'cluster';
  /** Always null: an analog hit is a name, not a structure. */
  structure: null;
  /** The source record's provenance label. */
  method?: MethodLabel | null;
  /** T479: the consolidation's verdict on a MIBiG hit, copied (`true` or `'borderline'` only: a hit that may not name the BGC is no analog hit). `null` for a FunBGCs entry and for a report written before T479. */
  label_eligible?: boolean | 'borderline' | null;
  label_reason?: string | null;
}

// antiSMASH's own core structure of the BGC's region, recorded and never used (`TierAStructurePrediction.hint_smiles`, T229,
// decision D15): the SMILES chains the consensus substrates of the region's modules in the order antiSMASH found, every
// module once, so it ASSUMES COLLINEARITY (`collinearity_assumed` is always true) and is a hint, not a prediction. It never
// fills `predicted_structure_smiles`, no scorer or service is run on it (`withheld`: {consumer: reason}) and no component
// shows it as predicted: since T236 the Chemical Structure tab shows it as text, titled and labelled as antiSMASH's hint (`hintSmiles()` in
// `utils/structureRoute.ts`), never on the structure canvas, and since T245 with PIKAChU's drawing under the same title. `structure_completeness` counts its wildcard atoms on the parsed structure (T113); null when it
// cannot be parsed. `region` is `region004`, `candidate_cluster` the JSON's `sc_number`, `ordering` the genes in the order
// antiSMASH assumed, `docking_used` whether docking domains settled it. `method` is `upstream:antiSMASH@<version>`.
// T245: `svg` is PIKAChU's drawing of the SMILES (`pikachu.general.svg_from_smiles`), made once per distinct SMILES by the Chemical Structure step
// beside its report: `chemical_structure/hints/<bgc>_hint_<n>.svg`, relative to the sample's results tree; `svg_method`
// `upstream:pikachu-chem@<version>`. Both null when it could not be drawn (a `routing-evidence` warning says why); absent in a
// report written before T245. `svg_content` is not in the report: the web server (`merge_step_reports`) embeds the file's text,
// which only the hint block shows (`hintSmiles()` hands it a view), never the structure canvas.
export interface HintSmiles {
  smiles: string;
  polymer: string;
  region: string;
  candidate_cluster: number;
  ordering: string[];
  docking_used: boolean;
  source: 'antismash.modules.nrps_pks.region_predictions';
  collinearity_assumed: true;
  structure_completeness?: StructureCompleteness | null;
  withheld: Record<string, string>;
  method: MethodLabel;
  svg?: string | null;
  svg_method?: MethodLabel | null;
  /** Added by the web server from `svg`, never written by the Chemical Structure step. */
  svg_content?: string | null;
}

// FunBGCeX's own RiPP precursor call (`TierAStructurePrediction.funbgcex_ripp_calls`, T372, decision 42), read from FunBGCeX 1.0.1's
// `<genome>_analysis.csv` value for value: never computed by FunSuite. A value the file does not hold is null and `not_recorded[<field>]`
// says why. `utils/funbgcexRippCall.ts` is the one reader of these fields (the T231 scan of `frontendGuidelines.test.mjs`).
export interface FunbgcexHomologue {
  /** `known_homologue full name`: FunBGCeX's closest FunBGCs protein ("DUF3328 protein ApgYe"). */
  name: string;
  /** `known_homologue FBGC or FPROT ID`: a FunBGCs id, not a MIBiG accession. */
  accession: string | null;
  /** `known_homologue_identity`: percent identity as FunBGCeX rounds it. */
  identity: number | null;
}

// A protein FunBGCeX called `RiPP PP`: its length, the repeat it wrote (followed by the KexB site it split at) and the count.
export interface FunbgcexRippPrecursor {
  locus_tag: string;
  length: number | null;
  repeated_sequence: string | null;
  repeat_count: number | null;
  not_recorded: Record<string, string>;
}

// A protein of the same cluster that FunBGCeX's own UstY test passes (`UstYa`, `PhomB` or `VicY` in its `Pfam`).
export interface FunbgcexUstyHomologue {
  locus_tag: string;
  /** FunBGCeX's `Pfam` value: the names of its own `fungalSM.hmm` profiles it kept for the protein, in its order. */
  funbgcex_pfam: string[];
  homologue: FunbgcexHomologue | null;
  not_recorded: Record<string, string>;
}

// One FunBGCeX cluster's call: `funbgcex_bgc` is its `BGC no.`, `source_file` the analysis file, `method` `upstream:funbgcex@<version>`.
export interface FunbgcexRippCall {
  funbgcex_bgc: string;
  precursors: FunbgcexRippPrecursor[];
  usty_homologues: FunbgcexUstyHomologue[];
  not_recorded: Record<string, string>;
  source_file: string;
  method: MethodLabel;
}

// One substrate an A domain whose predictors disagree may take in an alternative assembly (`AlternativesSearch.domains[].options`,
// T234, decision D17). The options of a domain are in a fixed order: the substrate the headline structure used first (option 0; the
// first call RAIChU can draw where the top call is one it cannot, T238), then the other predictors' calls in the engine's order of
// preference, then the headline tool's recorded top-k that still fits the cap (T238, decision D19). Substrates RAIChU is
// told the same thing for are ONE option (`substrate` is the first spelling met, the rest are `also_spelled`): `raichu_substrate`
// is RAIChU's own name for it, or its sentinel `**Unknown**` when it has none. `predictors` are the `predictor_calls` behind the
// option; [] = it comes from the headline tool's recorded top-k alone.
export interface SubstrateOption {
  substrate: string;
  raichu_substrate: string;
  also_spelled: string[];
  predictors: PredictorCall[];
}

// An A domain on which two or more predictors gave different substrates, and what it offers (at least two options).
export interface DisagreeingDomain {
  domain_id: string;
  locus_tag: string;
  options: SubstrateOption[];
  /**
   * The substrates of the headline tool's recorded top-k that were NOT added as options because the combinations would then have
   * exceeded the cap (T238, decision D19: the predictors' own calls first, then each recorded substrate one by one only while the
   * product fits), in the order recorded. [] = none was refused; absent in a report written before T238.
   */
  top_k_skipped?: string[];
}

// The substrate one alternative assembly gives one disagreeing domain: `option` indexes that domain's `options` (0 = the headline's).
export interface AlternativeChoice {
  domain_id: string;
  locus_tag: string;
  option: number;
  substrate: string;
  raichu_substrate: string;
  predictors: PredictorCall[];
}

// One alternative assembly of an A_ASSEMBLE locus whose predictors disagree (`TierAStructurePrediction.structure_alternatives`, T234,
// decision D17). The headline `predicted_structure_smiles` is rank 1 and is not repeated; alternatives rank from 2, fewest changed
// domains first. `choices` has one entry per disagreeing domain. `smiles` is RAIChU's output for those substrates (null with `error` when
// RAIChU could not assemble the combination). `structure_completeness` is the T113 flag: a fragment is kept and flagged. An alternative is
// NOT the predicted structure: `withheld` ({consumer: reason}) says no scorer or service is run on it, and it draws no SVG. Recorded and
// read by no component yet.
export interface StructureAlternative {
  rank: number;
  choices: AlternativeChoice[];
  smiles?: string | null;
  cyclic_smiles: string[];
  structure_completeness?: StructureCompleteness | null;
  /** T454: a core scaffold, like the headline; null/absent for no SMILES and for a report written before it. */
  structure_scope?: StructureScope | null;
  /** `upstream:raichu@<version>` when RAIChU produced the SMILES. */
  method?: MethodLabel | null;
  error?: string | null;
  withheld: Record<string, string>;
}

// One A domain whose module the headline assembly drew with the first call RAIChU can draw, because the domain's top call is a substrate
// it cannot (`TierAStructurePrediction.metadata.first_drawable_calls[]`, T238, decision D19). FunSuite's choice
// (`method` funsuite-heuristic:first-drawable-call) over the tool's top call, recorded so that nothing is hidden: the top call set aside
// stays a ranked alternative, `predicted_monomer_sequence` follows what RAIChU drew, and the domain's own record (`a_domains`) keeps
// what the predictors called. Absent from a record whose headline took every top call. The BGC page's ribbon and domain table say it, through
// `utils/firstDrawableCall.ts` (the one reader, T239).
export interface FirstDrawableCall {
  domain_id: string;
  locus_tag: string;
  top_call: { substrate: string; tool: string; method?: MethodLabel | null; confidence?: number | null };
  used_call: { substrate: string; tool: string; method?: MethodLabel | null; rank: number };
  method: MethodLabel;
  reason: string;
}

// What the Chemical Structure step did about the A domains whose predictors disagree (`TierAStructurePrediction.alternatives_search`, T234, decision D17).
// null = no assembly to vary (every route but A_ASSEMBLE, an assembly skipped, RAIChU assembled nothing, a report written before it);
// `domains: []` and `combinations: 1` = the predictors agree on every A domain. `combinations` counts every combination of the options, the
// headline's included; up to `cap` (TOOL_DEFAULTS assembly_cap, 8) every one is assembled, so a BGC costs at most `cap` RAIChU assemblies;
// above it none is and `combinatorial_cap_exceeded` is true (since T238 only when the predictors' own calls alone exceed it: a recorded
// top-k substrate is added only while the product fits). `attempted` + `not_tried` = `combinations` - 1; `duplicates_dropped` counts
// the attempted combinations whose SMILES repeats the headline's or an earlier alternative's.
export interface AlternativesSearch {
  cap: number;
  domains: DisagreeingDomain[];
  combinations: number;
  combinatorial_cap_exceeded: boolean;
  attempted: number;
  not_tried: number;
  duplicates_dropped: number;
  /** `funsuite-heuristic:assembly-alternatives`. */
  method: MethodLabel;
}

// T602 (board decision 68 D-C1 and D-C2; the user's decision of 2026-10-31, "join after both"): what the structure of a BGC is, once BGC Annotate's curated match and Chemical
// Structure's prediction are both known. Set by the join (`funsuite curated-join`, `chemical_structure/structure_of_record.json`) and put into the dataset by the server's merge;
// Chemical Structure's own report holds none of it. Read by `utils/structureOfRecord.ts` alone.
export type StructureOfRecordBasis = 'curated' | 'curated_analogue' | 'predicted' | 'none';

export interface StructureOfRecord {
  /** `curated` (S1: the curated compound set), `curated_analogue` (S2: the reference compound as an analogue, not claimed identical), `predicted` or `none`. */
  basis: StructureOfRecordBasis;
  /** Why, as the join recorded it. */
  reason: string;
  record_id?: string | null;
  label?: 'S1' | 'S2' | 'S3' | 'S4' | null;
  claim?: 'curated_compound_set' | 'curated_analogue' | 'analog_of' | 'none' | null;
  /** Every compound of the record's set, structured or not. */
  compound_names?: string[];
  /** The compounds that have a structure. */
  compound_keys?: string[];
  structure_origins?: string[];
  /** `funsuite-heuristic:structure-of-record`. */
  method: MethodLabel;
}

// A curated compound that has a structure (`TierAStructurePrediction.curated_structures`, T602): T601's compound with the origin of its structure
// (`curated:mibig:BGC0003307`, `curated:pubchem_name:FBGC00189`).
export interface CuratedStructure {
  key: string;
  name: string;
  inchikey?: string | null;
  smiles: string;
  formula?: string | null;
  mass?: number | null;
  /** `mibig`, `mibig_retired` or `pubchem_name`. */
  structure_source: string;
  structure_origin: string;
  sources?: string[];
  record_id: string;
  label: 'S1' | 'S2';
  claim: 'curated_compound_set' | 'curated_analogue';
  structure_conflict?: boolean | null;
  stereo_discrepancy?: boolean | null;
  /** MIBiG's own `classes` of the compound (T603), as recorded; empty = none recorded. */
  curated_classes?: string[];
  /** MIBiG's curated bioactivities of the compound (T601, carried by the join since T604); empty = none recorded. */
  bioactivities?: CuratedBioactivity[];
  /** The methods that establish the structure as MIBiG records them (NMR, mass spectrometry, X-ray ...), carried by the join since T618; empty = none recorded. */
  evidence?: CuratedEvidenceItem[];
  /** PIKAChU's drawing of `smiles`, relative to the results tree (T618); null = not drawn (`svg_error`) or a join made before T618. */
  svg?: string | null;
  /** `upstream:pikachu-chem@<version>`: who drew it; null with `svg`. */
  svg_method?: string | null;
  /** Why no drawing was made (a wildcard atom, a SMILES PIKAChU cannot parse or draw, PIKAChU not importable). */
  svg_error?: string | null;
  /** Not in the report: the server (`merge_step_reports`) embeds the text of the `svg` file when it is there and inside the sample's tree (T618). */
  svg_content?: string | null;
}

// MIBiG's A-domain substrates for a predicted A domain (`TierAStructurePrediction.curated_substrate_calls`, T602): recorded beside the predictor calls, never among them.
export interface CuratedSubstrateCall {
  domain_id: string;
  locus_tag: string;
  module?: string | null;
  substrate: string;
  substrates?: Array<{ name?: string; smiles?: string | null; proteinogenic?: boolean | null }>;
  tool: 'curated:mibig';
  score_type: 'curated';
  rank: number;
  entry: string;
  evidence_methods?: string[];
  method: MethodLabel;
}

// Whether the curated module architecture matched the predicted A domains (`TierAStructurePrediction.curated_architecture`, T602).
export interface CuratedArchitecture {
  entry: string;
  matched: boolean;
  reason: string;
  curated_a_domains: number;
  predicted_a_domains: number;
  method: MethodLabel;
}

// One A domain of a curated re-assembly (`CuratedReassembly.choices`, T617): MIBiG's own word for the substrate, what RAIChU is told for it, and whether RAIChU can draw it.
export interface CuratedReassemblyChoice {
  domain_id: string;
  locus_tag: string;
  module?: string | null;
  substrate: string;
  smiles?: string | null;
  raichu_substrate?: string | null;
  drawable: boolean;
  reason?: string | null;
  headline_substrate?: string | null;
}

// The structure re-assembled with the curated A-domain substrates by RAIChU, in the curated join (`TierAStructurePrediction.curated_reassembly`, T617): a ranked alternative, never the headline, never scored.
export interface CuratedReassembly {
  entry: string;
  status: 'assembled' | 'not_assembled' | 'not_requested';
  rank: number;
  score_type: 'curated';
  choices: CuratedReassemblyChoice[];
  undrawable: string[];
  smiles?: string | null;
  cyclic_smiles?: string[];
  structure_completeness?: StructureCompleteness | null;
  /** T454: a core scaffold, like the headline; null/absent for no SMILES and for a report written before it. */
  structure_scope?: StructureScope | null;
  same_as_headline?: boolean | null;
  reason?: string | null;
  error?: string | null;
  structure_method?: MethodLabel | null;
  withheld?: Record<string, string>;
  method: MethodLabel;
}

export interface TierAStructurePrediction {
  bgc_id: string;
  consensus_class: string;
  /** Since T233 a derived alias of `structure_route` ("Tier A" for A_ASSEMBLE and A_PARTIAL, else "Bypassed"), kept until 0.2.0. A "Tier A" record may hold no SMILES (A_PARTIAL). An older report keeps the tier it was stored with. The pages do not compare it (T231): `utils/structureRoute.ts` reads it for a report that has no `structure_route`. */
  tractability_tier: 'Tier A' | 'Bypassed' | string;
  status: string;
  a_domains: ADomainFeature[];
  /** Routing evidence per core protein (T227); null/absent = a report written before it, [] = no routing tool named a core. */
  cores?: CoreEvidence[] | null;
  /** The structure route of the BGC (T228): its cores' routes rolled up (REVIEW > B_CLASS > B_HOMOLOGY > A_PARTIAL > A_ASSEMBLE, tailoring cores left out). Since T233 it decides which engines run (RAIChU only for A_ASSEMBLE); null/absent = a report written before it, never inferred. */
  structure_route?: StructureRoute | null;
  route_reasons?: RouteReason[];
  /** True when the scaffold-forming cores' routes differ (T228). */
  mixed_locus?: boolean | null;
  /** Always false: no tailoring reaction is declared (T228). */
  tailoring_modelled?: boolean;
  /** `funsuite-heuristic:structure-routing`. */
  route_method?: MethodLabel | null;
  /** The closest characterised cluster by name, one per source (T229); [] = none, and in a report written before it. Never a structure. */
  analog_hit?: AnalogHit[];
  /** antiSMASH's own core structure of the BGC's region, one per candidate cluster (T229); [] = none, and in a report written before it. A hint, never a prediction. */
  hint_smiles?: HintSmiles[];
  /** Where `predicted_structure_smiles` came from (T233): "assembled" (RAIChU assembled it, only an A_ASSEMBLE locus allows it) or "none"; null/absent = a report written before it. */
  structure_source?: 'assembled' | 'none' | null;
  /** Other assemblies where the A-domain predictors disagree (T234); [] = the predictors agree, the cap was exceeded, another route, and a report written before it. Never the predicted structure, never scored. */
  structure_alternatives?: StructureAlternative[];
  /** The disagreeing domains, the number of combinations and whether the cap was exceeded (T234); null = no assembly to vary. */
  alternatives_search?: AlternativesSearch | null;
  /** FunBGCeX's own RiPP precursor call, carried by a RiPP record whose hunter had no antiSMASH region to read (T372); null/absent = not read (every other record, and a report written before it), [] = no FunBGCeX cluster of the BGC holds a `RiPP PP`. */
  funbgcex_ripp_calls?: FunbgcexRippCall[] | null;
  /** The structure of record of the BGC (T602): set by the join of Chemical Structure and BGC Annotate, null/absent when no join was made (an older tree). Read by `utils/structureOfRecord.ts` only. */
  structure_of_record?: StructureOfRecord | null;
  /** The curated compounds that have a structure (T602); [] for a basis that is not curated. */
  curated_structures?: CuratedStructure[] | null;
  /** True when the structure of record is curated: this record's prediction is kept for benchmarking and is not the chemistry of the BGC (T602). */
  superseded_by_curated?: boolean | null;
  /** MIBiG's A-domain substrates where the curated module architecture matches (T602). */
  curated_substrate_calls?: CuratedSubstrateCall[] | null;
  curated_architecture?: CuratedArchitecture | null;
  /** The structure re-assembled with the curated substrates (T617): a ranked alternative, null/absent when none was due. Not read by any view yet. */
  curated_reassembly?: CuratedReassembly | null;
  predicted_monomer_sequence: string[];
  predicted_structure_smiles?: string | null;
  predicted_structure_cyclic_smiles?: string[];
  // Is the SMILES a whole molecule (T113)? For a `partial` one `bgc_map_match_score` is null and
  // `metadata.withheld.bgc_map` holds the reason: BGC-MAP was not run on it.
  structure_completeness?: StructureCompleteness | null;
  // What the SMILES is (T454, decision 56 Q9.2): `core_scaffold` while no tailoring is modelled (always: `tailoring_modelled` is false), `structure_scope_method` is
  // `funsuite-heuristic:structure-scope`. Absent when the record holds no SMILES and in a report written before T454 (never inferred); `utils/structureCompleteness.ts` is the one reader.
  structure_scope?: StructureScope | null;
  structure_scope_method?: MethodLabel | null;
  raichu_pathway_svg?: string | null;
  raichu_pathway_svg_content?: string | null;
  raichu_product_svg?: string | null;
  raichu_product_svg_content?: string | null;
  raichu_svg?: string | null;
  raichu_details?: {
    /** "antismash_region" | "synthetic" | "fungal_ripp_hunter" | "none". */
    source_mode?: string;
    /** The antiSMASH region GenBank selected for this BGC (by antiSMASH evidence or coordinate overlap), or null. */
    region_file?: string | null;
    /** Why RAIChU could not parse that region file, when it fell back to the synthetic path. */
    region_parse_error?: string | null;
    /**
     * Why this BGC has no structure: the RAIChU assembly raised ("<type>: <message>"), nothing could be
     * assembled ("no collinear module ..."), or, for a RiPP, its region GenBank could not be read
     * (`source_mode` "none").
     */
    error?: string | null;
    /** Which diagram RAIChU did not draw and why (T115); the SMILES is kept. */
    svg_error?: string | null;
    /** The reasons of the cyclic products that could not be written as SMILES (T115). */
    cyclic_products_failed?: string[];
    cyclisation_type?: string;
    /** RiPP branch of a report written before T233 only (`source_mode` "fungal_ripp_hunter"): always false, no macrocyclisation is declared to RAIChU. Since T233 the hunter reports candidates and RAIChU does not run. */
    is_cyclic?: boolean;
    modules_count?: number;
    cyclic_products_count?: number;
    /** Installed RAIChU version that produced the structure. */
    raichu_version?: string;
    /** Modules whose substrate a predictor actually called. */
    substrates_called?: number;
    /** Always 0: FunSuite declares no tailoring reaction to RAIChU. */
    tailoring_reactions_declared?: number;
    /** Always 0: FunSuite declares no macrocyclisation to RAIChU. */
    macrocyclisations_declared?: number;
    /** Whether the assembly line carries an antiSMASH-annotated TE/TD; none is injected. */
    termination_domain_present?: boolean;
    /** Per-module substrate provenance; one entry per assembly-line module. */
    modules?: RaichuModuleProvenance[];
    /** FunSuite regex hypothesis, not a tool call (method: funsuite-heuristic:ripp-hunter). */
    ripp_family_hypothesis?: string;
    /** FunSuite regex hypothesis for the leader/core boundary, not a tool call. */
    cleavage_hypothesis?: string;
    ripp_hunter_method?: MethodLabel;
    core_peptide?: string;
    full_precursor?: string;
    machinery?: string[];
    [key: string]: unknown;
  };
  bgc_map_match_score?: number | null;
  method?: MethodLabel | null;
  // A Bypassed record: `reason` (why: the route's own words, or T204's sentence), and for one whose locus holds an iterative
  // PKS core `gate_rule` and `iterative_pks_evidence` (a list of `IterativePksEvidence`; read through `utils/bypassReason.ts`,
  // which drops an entry that is not one). A Tier A record: `tools_executed`, `engine`, ... (see the guide, 2.3), and, when the
  // headline used the first call RAIChU can draw for an A domain whose top call it cannot (T238, decision D19),
  // `first_drawable_calls` (a list of `FirstDrawableCall`; read through `utils/firstDrawableCall.ts`, T239). T430: why a tool gave the
  // record nothing, only when it was meant to run for it and did not: `metadata.bgc_map_error` (an Assembled record with a SMILES and no
  // BGC-MAP score: `skipped (--skip-bgc-map)`, else the report's BGC-MAP warnings for the BGC), `metadata.raichu_error` (RAIChU did not run for an
  // Assembled record: `skipped (--skip-raichu)` or `skipped (--engine <engine> runs no RAIChU)`; a RAIChU that ran and failed says so in
  // `raichu_details.error`), `metadata.ripp_hunter_error` (the precursor hunter did not run for a RiPP: `skipped (--skip-ripp)` or the
  // `ripp-hunter` warning's text) and `metadata.paras_requested` (`true` on every record of a run that asked for PARAS); all absent from a
  // report older than T430. The views read them through `utils/toolStates.ts` and `utils/serviceReasons.ts`.
  metadata?: JsonObject;
}

// One ChemOnt class CHAMOIS predicts for a BGC (`ChamoisPrediction.classes`, T51).
export interface ChamoisClass {
  chemont_id: string;
  name: string;
  probability: number;
}

// CHAMOIS' answer for the region GenBank of one BGC (`ChemicalClassification.chamois`, T51):
// the ChemOnt classes predicted from its genes, every class at or above `probability_threshold`
// (FunSuite's floor, 0.9 since 2026-11-08: `TOOL_DEFAULTS["chamois"]["min_probability"]`; a report written before holds upstream's own call, 0.5,
// and the classes above it, which `utils/chamois.ts` reads at 0.9 too), in the model's class order. `method` is
// `upstream:chamois@<version>`. A producer separate from ClassyFire: it never fills the
// `classyfire_*` fields.
export interface ChamoisPrediction {
  method: MethodLabel;
  genbank_file: string;
  record_name: string;
  genes?: number | null;
  information_content?: number | null;
  probability_threshold: number;
  classes: ChamoisClass[];
}

// How a ClassyFire answer was matched to the structure asked about (T462, board decision 57; `consolidation/models.py` `CLASSYFIRE_MATCHED_ON`):
// `metadata.classyfire.matched_on` of a Chemical Classification record. `exact_inchikey`: the entity answered is the one of the InChIKey asked for.
// `stereo_free_inchikey`: the service answered the entity of the structure WITHOUT its stereochemistry (the first block of the InChIKey is the same
// and the second is the standard stereo-free `UHFFFAOYSA`), so the `classyfire_*` labels are that compound's class, flagged. A record written
// before T462 has no `matched_on`: "not recorded", never inferred (`utils/classyfireMatch.ts` is the one reader).
export type ClassyFireMatchedOn = 'exact_inchikey' | 'stereo_free_inchikey';

// The keys T462 adds to `metadata.classyfire` (the rest of the block is the service's answer with its ChemOnt ids, T39): `inchikey` is the key
// FunSuite asked about (RDKit's, for the SMILES), `entity_inchikey` the key of the entity that answered, `matched_on` how the two relate.
export interface ClassyFireMatchKeys {
  inchikey?: string | null;
  entity_inchikey?: string | null;
  matched_on?: ClassyFireMatchedOn | null;
}

// The classification of ONE curated compound of a BGC (`ChemicalClassification.curated_compounds`, T603, board decision 68 D-C5: every compound is a record, none a headline). The
// tools' answers sit beside MIBiG's own `curated_classes`, never over them; a field is null where its tool gave no answer (`metadata.npclassifier_error` / `classyfire_error` / `withheld` say why).
export interface CuratedCompoundClassification {
  key: string;
  name: string;
  smiles: string;
  structure_origin: string;
  structure_source: string;
  record_id: string;
  label: 'S1' | 'S2';
  claim: 'curated_compound_set' | 'curated_analogue';
  curated_classes?: string[];
  structure_completeness?: StructureCompleteness | null;
  npclassifier_pathway?: string | null;
  npclassifier_superclass?: string | null;
  npclassifier_class?: string | null;
  classyfire_kingdom?: string | null;
  classyfire_superclass?: string | null;
  classyfire_class?: string | null;
  classyfire_subclass?: string | null;
  funsuite_rule_based_class?: string | null;
  method: MethodLabel;
  metadata?: Record<string, unknown>;
}

// The BGC's class as the SET of its curated compounds' classes (`ChemicalClassification.class_set`, T603): no single headline, `class_disagreement` when two compounds differ in a vocabulary.
export interface CuratedClassSet {
  basis: 'curated' | 'curated_analogue';
  compounds: number;
  classes?: Record<string, string[]>;
  compounds_answered?: Record<string, number>;
  class_disagreement?: boolean;
  disagreement_in?: string[];
  method: MethodLabel;
}

// The superseded prediction's classes, for the benchmark of the structure engine only (`ChemicalClassification.predicted_benchmark`, T603): never the class of the BGC.
export interface PredictedBenchmark {
  smiles: string;
  structure_completeness?: StructureCompleteness | null;
  /** T454: the scope of the predicted scaffold, carried; null/absent = not recorded. */
  structure_scope?: StructureScope | null;
  npclassifier_pathway?: string | null;
  npclassifier_superclass?: string | null;
  npclassifier_class?: string | null;
  npclassifier?: Record<string, unknown> | null;
  withheld?: Record<string, string>;
  note: string;
  method: MethodLabel;
}

export interface ChemicalClassification {
  bgc_id: string;
  predicted_structure_smiles?: string | null;
  // The flag of the SMILES (T113), copied from the Chemical Structure step or set by the Chemical Classification step's own check. For a `partial`
  // structure neither tool was asked: the `classyfire_*` and `npclassifier_*` fields are null and
  // `metadata.withheld.classyfire` / `.npclassifier` hold the reason. BGC-MAC and CHAMOIS read the
  // region GenBank file, not the SMILES, and are unaffected.
  structure_completeness?: StructureCompleteness | null;
  // The Chemical Structure record's route, copied and not judged (T230): its locus route, where its SMILES came from and the entry of its
  // `route_reasons` that decided the route (T240: the first that explains it). All three are null/absent for a Chemical Structure report
  // written before the route existed (never inferred). A route that is not A_ASSEMBLE holds no SMILES, so NP-Classifier and ClassyFire were not asked: `metadata.withheld.classyfire` /
  // `.npclassifier` hold `route <name>: no structure is predicted for this route`. BGC-MAC, CHAMOIS, the MIBiG class and the
  // rule-based class run for every route, SKIP included. No component reads these yet (phase 3).
  structure_route?: StructureRoute | null;
  structure_source?: 'assembled' | 'none' | null;
  structure_route_reason?: RouteReason | null;
  // The Chemical Structure record's `structure_scope`, copied (T454): `core_scaffold` says the NP-Classifier and ClassyFire classes are of the predicted core scaffold, not of the
  // final metabolite. Null/absent for no SMILES and for a Chemical Structure report written before T454 (never inferred). `utils/structureCompleteness.ts` is the one reader.
  structure_scope?: StructureScope | null;
  // The Chemical Structure record's `metadata.gene_scope`, carried (T470): the genes the SMILES was made from. Null/absent for a Chemical Structure report written before T443 b (never inferred).
  structure_gene_scope?: StructureGeneScope | null;
  // When a service has no answer for this record although the run asked for it and the structure was
  // not withheld, `metadata.classyfire_error` / `metadata.npclassifier_error` (T141) say why: the
  // report's own warning for this SMILES (e.g. `HTTP 500 from ClassyFire ...`, or upstream NP-Classifier's own
  // exception text), `skipped (--skip-<service>, or <service>.enabled: false in the config)` or `no predicted
  // SMILES`, with `metadata.classyfire_http_status` (a number) when the failure had one (NP-Classifier runs
  // locally since T191 and writes none; an older report may carry `npclassifier_http_status`). Absent when the service answered, for a withheld structure
  // (`metadata.withheld`) and in reports older than T141; `utils/serviceReasons.ts` reads them. The views name every tool that gave a record
  // nothing, with its state and these reasons (`utils/toolStates.ts`).
  classyfire_kingdom?: string | null;
  classyfire_superclass?: string | null;
  classyfire_class?: string | null;
  classyfire_subclass?: string | null;
  npclassifier_pathway?: string | null;
  npclassifier_superclass?: string | null;
  npclassifier_class?: string | null;
  // The BGC Mining MIBiG top hit's `cluster_type`, copied verbatim (T106): MIBiG's biosynthetic class as
  // KnownClusterBlast writes it (`PKS`, `NRPS:Type I`, `terpene`), not a ChemOnt or NPClassifier
  // class. null when there is no hit, the hit carries no class (FunBGCeX) or the Chemical Classification step could not read
  // it; `metadata.mibig_chemical_class_reason` says which.
  mibig_chemical_class?: string | null;
  // T603 (board decision 68): for a joined run `mibig_chemical_class` is MIBiG's `class:subclass` of the S1/S2 donor ("; "-joined; null with the reason in `metadata.mibig_chemical_class_reason` for an S3/S4
  // or FunBGCs-only donor; `metadata.mibig_chemical_class_source` says `mibig_biosynthesis_classes` or, for a run with no join, `kcb_cluster_type`), and KnownClusterBlast's own `cluster_type` of the top hit
  // stays `kcb_cluster_type`, as evidence. A BGC whose structure of record is curated has one record per curated compound (`curated_compounds`), their class set and `class_disagreement` (`class_set`), and
  // the superseded prediction's classes only in `predicted_benchmark`; all four are null/absent in a report written before T603 or for a BGC with no curated compound.
  kcb_cluster_type?: string | null;
  curated_compounds?: CuratedCompoundClassification[] | null;
  class_set?: CuratedClassSet | null;
  predicted_benchmark?: PredictedBenchmark | null;
  funsuite_rule_based_class?: string | null;
  scaffold_family?: string | null;
  confidence?: number | null;
  // BGC-MAC (decision 55, T455): NOT DISPLAYED. The web does not run it and shows nothing of it; these fields stay in the contract because a
  // report from an older run, or from `funsuite chemical-classification --bgc-mac` (opt-in on the CLI and in Snakemake), still carries them
  // and must load unchanged. They are a secondary opinion that never sets a class: `bgc_mac_role` is `secondary_opinion` and
  // `bgc_mac_correctness_note` the measured correctness (6 of 21 characterised Af293 clusters; the probability does not predict correctness;
  // trained on MIBiG 4.0). All are null when BGC-MAC was not run (`metadata.bgc_mac_requested` false; the report's `metadata.bgc_mac` is
  // `not_requested`); `metadata.bgc_mac_error` (T429) says why this record has no value: for a run that did not ask for it, or for a BGC antiSMASH did not predict (T634: BGC-MAC follows CHAMOIS's skip rule), a text that starts `skipped (` (the producer's word for a tool the run did not run), else the report's warning for this BGC. No file of `web/src`
  // outside this one reads them (`frontendGuidelines.test.mjs`).
  bgc_mac_prediction?: string | null;
  bgc_mac_probabilities?: Record<string, number> | null;
  bgc_mac_top_probability?: number | null;
  bgc_mac_role?: 'secondary_opinion' | null;
  bgc_mac_correctness_note?: string | null;
  // CHAMOIS is opt-in (T101): null when the run did not ask for it (`metadata.chamois_requested`
  // is false: nothing ran), or when it was requested and gave this BGC no prediction
  // (`metadata.chamois_error` says why; `skipped (no antiSMASH region: ...)` for a BGC antiSMASH did not predict, T631: no failure);
  // reports older than T101 have no `chamois_requested`.
  // `utils/chamois.ts` tells these apart and the views render an empty state for each.
  chamois?: ChamoisPrediction | null;
  method?: MethodLabel | null;
  metadata?: JsonObject;
}

// One Deep-PK endpoint for one SMILES, as the Deep-PK web service returned it (T91).
// `prediction` is a number or a label (e.g. `Safe`); `probability` is the service's
// `Probability` (classification endpoints only); `interpretation` is its text verbatim (it may
// hold HTML line breaks, or the string `None`). The API has no task or unit field: `task` is
// `classification` when a probability came back, else `regression`.
export interface DeepPKEndpointPrediction {
  category: string;
  name: string;
  task: 'classification' | 'regression';
  prediction: number | string;
  probability?: number | null;
  interpretation?: string | null;
}

// Deep-PK's answer for the predicted SMILES of one BGC (`BioactivityProperties.deeppk`, T91):
// `method` is `upstream:deep-pk@<retrieval date>` (the API exposes no version).
export interface DeepPKProfile {
  method: MethodLabel;
  submitted_smiles: string;
  pred_type: string;
  job_id: string;
  retrieved_at: string;
  endpoints: DeepPKEndpointPrediction[];
  /** The provenance of the answer, with the hash of the response received (T452); absent in a report written before it. */
  response?: RestResponse | null;
}

// A bioactivity MIBiG curated for a compound, shown beside the predictions (`CuratedCompoundProfile.curated_bioactivities`, T604, D-C6 A): an OBSERVATION, never a prediction;
// `label` is always `observed (curated)`.
export interface CuratedBioactivityObservation {
  name: string;
  observed?: boolean | null;
  references?: string[];
  label?: 'observed (curated)';
}

// A predicted Deep-PK endpoint that contradicts a curated observation under an explicit mapping rule (T604).
export interface PredictedActivityContradiction {
  curated_name: string;
  curated_observed: boolean;
  source: 'deeppk';
  endpoint: string;
  predicted: string;
  rule: string;
}

// What the comparison of a compound's predictions with its curated observations did (T604): `compared` 0 means no rule paired anything and `reason` says why (not agreement).
export interface CuratedActivityComparison {
  rules?: number;
  compared?: number;
  reason?: string | null;
  method: MethodLabel;
}

// The properties of ONE curated compound of a BGC (`BioactivityProperties.curated_compounds`, T604). The values are PREDICTIONS computed on the curated structure (their provenance is in
// `metadata.provenance`); the observations are MIBiG's. `contradicts_curated` is null when nothing could be compared (never read as "agrees").
export interface CuratedCompoundProfile {
  key: string;
  name: string;
  smiles: string;
  structure_origin: string;
  structure_source: string;
  record_id: string;
  label: 'S1' | 'S2';
  claim: 'curated_compound_set' | 'curated_analogue';
  structure_completeness?: StructureCompleteness | null;
  molecular_weight?: number | null;
  logp?: number | null;
  tpsa?: number | null;
  hbd?: number | null;
  hba?: number | null;
  qed?: number | null;
  lipinski_violations?: number | null;
  deeppk?: DeepPKProfile | null;
  curated_bioactivities?: CuratedBioactivityObservation[];
  contradicts_curated?: boolean | null;
  contradictions?: PredictedActivityContradiction[];
  activity_comparison?: CuratedActivityComparison | null;
  method?: MethodLabel | null;
  metadata?: JsonObject;
}

// The local properties of the superseded prediction of a curated BGC, for the benchmark of the structure engine only (`BioactivityProperties.predicted_benchmark`, T604): never the BGC's
// properties and never sent to Deep-PK.
export interface PredictedProfileBenchmark {
  smiles: string;
  structure_completeness?: StructureCompleteness | null;
  /** T454: the scope of the predicted scaffold, carried; null/absent = not recorded. */
  structure_scope?: StructureScope | null;
  molecular_weight?: number | null;
  logp?: number | null;
  tpsa?: number | null;
  hbd?: number | null;
  hba?: number | null;
  qed?: number | null;
  lipinski_violations?: number | null;
  admet_ai?: Record<string, unknown> | null;
  withheld?: Record<string, string>;
  note: string;
  method?: MethodLabel | null;
}

// Bioactivity & Properties record. `molecular_weight` is the PIKAChU average mass of the predicted SMILES
// (`upstream:pikachu-chem@<version>`); `logp`, `tpsa`, `hbd`, `hba`, `qed` and
// `lipinski_violations` come from ADMET-AI (`upstream:admet-ai@<version>`, T40) and are null
// when ADMET-AI was skipped or could not parse the SMILES. `deeppk` is the Deep-PK service's
// own profile (T91), kept apart from the ADMET-AI fields. Deep-PK is opt-in (T95): `deeppk` is
// null when the run did not ask for it (`metadata.deeppk_requested` is false: nothing was sent),
// when there is no SMILES, or when the service did not predict it (`metadata.deeppk_error`);
// reports older than T95 have no `deeppk_requested`. `utils/deeppk.ts` tells these apart and the
// views render an empty state for each, never a zero. `rotatable_bonds`, the
// five `*_score` fields and `predicted_targets` are always null / empty (`not_computed` in
// `metadata.provenance`). Consumers must render an empty state for a null, never a 0.
export interface BioactivityProperties {
  bgc_id: string;
  predicted_structure_smiles?: string | null;
  // The flag of the SMILES (T113). For a `partial` structure the molecular weight, the ADMET-AI
  // fields and `deeppk` are null and `metadata.withheld.molecular_weight` / `.admet_ai` / `.deeppk`
  // hold the reason: a mass, a QED or a toxicity endpoint of a fragment is not a property of any
  // compound, and nothing was sent to Deep-PK for it.
  structure_completeness?: StructureCompleteness | null;
  // The Chemical Structure record's route, copied and not judged (T230), through the Chemical Classification record when that is the report the Bioactivity & Properties step reads;
  // null/absent for a report written before the route existed. A route that is not A_ASSEMBLE holds no SMILES, so the
  // molecular weight, the ADMET-AI fields and `deeppk` are null and `metadata.withheld.molecular_weight` / `.admet_ai` /
  // `.deeppk` hold `route <name>: no structure is predicted for this route`. The Bioactivity & Properties step has no BGC-level tool. No component reads these yet.
  structure_route?: StructureRoute | null;
  structure_source?: 'assembled' | 'none' | null;
  structure_route_reason?: RouteReason | null;
  // The Chemical Structure record's `structure_scope`, copied (T454): `core_scaffold` says every value below is of the predicted core scaffold, not of the final metabolite.
  // Null/absent for no SMILES and for a report written before T454 (never inferred). `utils/structureCompleteness.ts` is the one reader.
  structure_scope?: StructureScope | null;
  // The Chemical Structure record's `metadata.gene_scope`, carried through the Chemical Classification record (T470): the genes the SMILES was made from. Null/absent when not recorded (never inferred).
  structure_gene_scope?: StructureGeneScope | null;
  molecular_weight?: number | null;
  logp?: number | null;
  tpsa?: number | null;
  hbd?: number | null;
  hba?: number | null;
  rotatable_bonds?: number | null;
  qed?: number | null;
  lipinski_violations?: number | null;
  antibacterial_score?: number | null;
  antifungal_score?: number | null;
  cytotoxic_anticancer_score?: number | null;
  antiviral_score?: number | null;
  immunosuppressive_score?: number | null;
  predicted_targets?: string[];
  deeppk?: DeepPKProfile | null;
  // T604 (board decision 68 D-C1, D-C6): one profile per curated compound; the fields above are then null and the prediction's local values are in `predicted_benchmark`.
  curated_compounds?: CuratedCompoundProfile[] | null;
  predicted_benchmark?: PredictedProfileBenchmark | null;
  method?: MethodLabel | null;
  metadata?: JsonObject;
}

export interface ConsolidatedBGC {
  consolidated_id: string;
  scaffold: string;
  consensus_class: string;
  /** The evidence tier (T443 d): an `EvidenceTier` word, or a `LegacyTierWord` in a report written before it. Read by `utils/evidenceTier.ts` alone. */
  consensus_tier: EvidenceTier | LegacyTierWord | string;
  max_start: number;
  max_end: number;
  organism?: string;
  strain?: string;
  /** Span of the first cassis.pl (CASSIS) prediction of the BGC (T33); antiSMASH's own CASSIS is not copied here. */
  cassis_boundaries?: [number, number] | null;
  /** Every CASSIS prediction, of antiSMASH's own CASSIS and of cassis.pl, that came with the BGC (T259). */
  cassis_boundary_evidence?: CassisBoundaryEvidence[];
  genes: GeneFeature[];
  /** The envelope as an extent (T443 b); absent or `null` is "not recorded" (a report written before it). */
  envelope?: EnvelopeExtent | null;
  /** The core extent (T443 b): absent or `null` is "not recorded", never an empty core (that is `status: 'empty'`). */
  core?: CoreExtent | null;
  /**
   * The id this BGC had before the split rule cut it (`BGC_050_NC_007201.1` for `BGC_050a_...`), T443 c; `null` or absent for a
   * BGC that is whole. Said on the BGC page and in the Explorer by `utils/bgcSplit.ts` alone.
   */
  split_from?: string | null;
  /** The version of the split rule the BGC was made with; absent or `null` is "not recorded" (a report written before part c). */
  split_rule_version?: string | null;
  /** The BGC's anchors (T443 c): `[]` is "no anchor", absent or `null` "not recorded". */
  anchors?: BgcAnchor[] | null;
  /** The version of the tier rule `consensus_tier` was made with (T443 d); absent or `null` is "not recorded": the tier is then a tool-count word. */
  tier_rule_version?: string | null;
  /** What the tier was read from (T443 d); absent or `null` is "not recorded". */
  tier_basis?: TierBasis | null;
  tool_predictions: ToolEvidence[];
  mobilome: MobilomeContext;
  /**
   * BiG-SCAPE's gene cluster family. Written only for a cohort run of two or more genomes (T451, decision 56); a single
   * genome reports `reference_family` instead. A report written before T451 may hold one from a single genome.
   */
  gcf_id?: string | null;
  /** The MIBiG entries in the BiG-SCAPE family of the BGC (T451); null: none, or the run compared with no references. */
  reference_family?: ReferenceFamily | null;
  mibig_top_hit?: MibigHit | null;
  /**
   * Whether the MIBiG search covered this BGC (T444): `searched`, `no_query_proteins` (nothing was sent to DIAMOND, so a BGC with no `mibig_top_hit` was
   * not searched) or `skipped_parser_hit`. Absent or `null` is "not recorded" (a report written before it, or a skipped search): never inferred.
   * Read by `utils/toolStates.ts` `mibigBgcSearch` alone.
   */
  mibig_search?: MibigBgcSearch | null;
  funbgcs_similar_bgc?: FunbgcsSimilarBgc | null;
  structure_prediction?: TierAStructurePrediction | null;
  chemical_classification?: ChemicalClassification | null;
  bioactivity_properties?: BioactivityProperties | null;
  /** BGC Annotate's summary of the BGC (T263); null in the consolidated report, set by the server's merge. */
  annotation?: BgcAnnotationInDataset | null;
  // `funsuite-heuristic:consensus-sweep` on every record written by the FunSuite Consensus Merger.
  method?: MethodLabel | null;
  metadata?: JsonObject;
}

/**
 * A `tyr`-family gene of a Gene Prediction sequence with its Pfam / starfish evidence (T621): a Pfam-only gene is a captain-family gene, never a captain call; a starfish YR call is a captain on a Starship sequence (T634). The BGC Annotate role
 * `starship_machinery` reads it. Coordinates are 1-based inclusive.
 */
export interface StarshipCaptainCandidate {
  locus_tag: string;
  start: number;
  end: number;
  strand: 1 | -1;
  source: 'family_domain' | 'starfish' | 'both';
  label: string;
  profile?: string | null;
  domain_coverage?: number | null;
  split_across_frames: boolean;
  pfam_release?: string | null;
  method?: string | null;
  pfam_hits: Record<string, unknown>[];
}

/**
 * Candidate Starship captain from a single-genome starfish run (T31, T77): a tyrosine-recombinase
 * gene confirmed by the starfish YR profiles, with its `sketch` neighbourhood. Not an element:
 * `boundaries` is always null. Every value is upstream's (`method: upstream:starfish@<version>`).
 * Coordinates are 1-based inclusive.
 */
export interface StarfishCaptain {
  tool_name: 'starfish';
  gene_id: string;
  contig: string;
  start: number;
  end: number;
  strand: 1 | -1;
  /** `sketch` neighbourhood ID without the genomeID prefix, e.g. `s00001`. */
  neighbourhood_id: string;
  /** Span of the sketch neighbourhood: not element boundaries. */
  neighbourhood_start: number;
  neighbourhood_end: number;
  gene_origin: 'predicted' | 'existing';
  /** Best `YRsuperfams.p1-512.hmm` profile hit, verbatim, or null without a hit. */
  captain_family?: string | null;
  family_evalue?: number | null;
  family_bitscore?: number | null;
  method: MethodLabel;
  boundaries: null;
  boundary_method: 'not_computed';
  scope: 'single-genome';
}

/**
 * One pair of the BiG-SCAPE run's `<bin>_c<cutoff>.network` files (`metadata.bigscape.edges`,
 * T48). Every value is upstream's: BiG-SCAPE selects the pairs with `distance < cutoff` and writes
 * the four metrics rounded to two decimals, so a written `distance` can equal the cutoff.
 * `source` / `target` are staged records (`<tool>_<scaffold>_<original id>`); `source_bgc` /
 * `target_bgc` the `consolidated_id` holding each record, or null when none does.
 */
export interface BigscapeEdge {
  source: string;
  target: string;
  distance: number;
  jaccard: number;
  adjacency: number;
  dss: number;
  bin: string;
  source_bgc?: string | null;
  target_bgc?: string | null;
}

/**
 * One MIBiG entry in the BiG-SCAPE family of a consolidated BGC (T451, data dictionary §1.I): every value is BiG-SCAPE's.
 * `distance` (with `jaccard`, `adjacency`, `dss`) is the pair BiG-SCAPE wrote between a record of the BGC and the entry
 * (`distance < cutoff`); null when the entry is in the family through another record.
 */
export interface ReferenceFamilyMember {
  accession: string;
  family_id: string;
  distance?: number | null;
  jaccard?: number | null;
  adjacency?: number | null;
  dss?: number | null;
  via_records?: string[];
  via_tools?: string[];
}

/** The MIBiG entries in the BiG-SCAPE family of a consolidated BGC at the run's cutoff (T451, data dictionary §1.J). */
export interface ReferenceFamily {
  /** `upstream:big-scape@<version>`. */
  method: MethodLabel;
  mibig_version: string;
  cutoff: number;
  family_ids?: string[];
  references: ReferenceFamilyMember[];
}

/**
 * `ConsolidatedSampleReport.metadata.bigscape`: the consolidation's BiG-SCAPE run (data
 * dictionary §1.A). `completed` carries the run and its below-cutoff `edges`; `skipped` only a
 * `reason` (since T431 `--skip-bigscape` is recorded too). Absent only in a report written before T48, or before T431 for a
 * skipped run.
 */
export interface BigscapeMetadata {
  status: 'completed' | 'skipped';
  reason?: string | null;
  /** `upstream:big-scape@<version>` on a completed run. */
  method?: MethodLabel | null;
  reused?: boolean | null;
  output_dir?: string | null;
  run_label?: string | null;
  /** The `--gcf-cutoffs` value of the run; an edge exists when `distance < cutoff`. */
  cutoff?: number | null;
  classify?: string | null;
  mix?: boolean | null;
  records_staged?: number | null;
  cds_skipped?: number | null;
  records_in_gcfs?: number | null;
  gcf_count?: number | null;
  edges?: BigscapeEdge[];
  /** T451 (absent in an older report: not recorded): how many genomes the run compared. */
  genomes?: number | null;
  /** Whether the BGCs carry a `gcf_id`: false for one genome, with `gcf_reason`. */
  gcf_reported?: boolean | null;
  gcf_reason?: string | null;
  /** The MIBiG release the run compared with; null: no references. */
  mibig_version?: string | null;
  reference_set?: string | null;
  bgcs_with_reference_family?: number | null;
  reference_entries?: number | null;
}

/**
 * `ConsolidatedSampleReport.metadata.mibig_blast` (T431; data dictionary §1.E): what the consolidation's MIBiG search did.
 * `completed` carries `summary` (the sentence the run log prints: the producer's own words), `outcome` (where the search
 * ended: `ranked`, `nothing_queried`, `diamond_returned_no_rows`, `all_rows_filtered`, `all_references_dropped`,
 * `not_recorded`) and the counts behind it; `skipped` only a `reason`. Absent in a report written before T431, which says
 * nothing about whether a BGC with no hit was searched (`utils/toolStates.ts` words that).
 */
export interface MibigBlastMetadata {
  status: 'completed' | 'skipped';
  reason?: string | null;
  /** `upstream:antismash-kcb-algorithm@<version>` on a completed search. */
  method?: MethodLabel | null;
  summary?: string | null;
  outcome?: string | null;
  bgcs_seen?: number | null;
  bgcs_searched?: number | null;
  bgcs_ranked?: number | null;
  bgcs_skipped_parser_hit?: number | null;
  bgcs_no_query_proteins?: number | null;
  query_proteins?: number | null;
}

/** What the MIBiG search did for a tool prediction, or rolled up for a BGC (T444; data dictionary §2.L). */
export type MibigSearchState = 'searched' | 'no_query_proteins' | 'skipped_parser_hit';

/** A CDS the MIBiG search could not send to DIAMOND for lack of a protein (T444; data dictionary §2.L): `source` is `region_gbk` or `assembly`, `reason` the producer's words. */
export interface MibigUntranslatableCds {
  cds: string;
  source: string;
  reason: string;
}

/** What the MIBiG search did for one tool prediction of a BGC (T444; data dictionary §2.L): the counts of `search.diagnostics.per_bgc` of `<sample>_mibig_blast.json`. */
export interface MibigPredictionSearch {
  bgc_key: string;
  tool_name: string;
  original_id: string;
  status: MibigSearchState;
  /** Why nothing was sent when `status` is `no_query_proteins`; null otherwise. */
  reason?: string | null;
  /** `region_gbk` or `assembly`; null when no source gave a protein. */
  protein_source?: string | null;
  query_proteins?: number | null;
  dropped_no_translation?: number | null;
  dropped_too_short?: number | null;
  dropped_duplicate_name?: number | null;
  untranslatable_cds?: MibigUntranslatableCds[];
  region_gbk_problem?: string | null;
  parser_hit_accession?: string | null;
}

/**
 * `ConsolidatedBGC.mibig_search` (T444; data dictionary §2.L): whether the MIBiG search covered the BGC. `status` rolls up the predictions' (`searched` when
 * any was searched, else `skipped_parser_hit`, else `no_query_proteins` with the first prediction's `reason`). A BGC with no `mibig_top_hit` and the status
 * `searched` is "searched, no hit"; with `no_query_proteins` it was not searched, which is no answer.
 */
export interface MibigBgcSearch {
  status: MibigSearchState;
  reason?: string | null;
  /** `funsuite-heuristic:mibig-search-status`. */
  method?: MethodLabel | null;
  predictions: MibigPredictionSearch[];
}

/**
 * `ConsolidatedSampleReport.metadata.corefinder` (typed in T431; data dictionary §1.F): the consolidation's CoreFinder run.
 * `completed` names the run integrated (`output_dir`, `reused`, `reused_from`, `bgcs_enriched`), `skipped` carries a `reason`,
 * `failed` the upstream `error` (the report then holds no CoreFinder evidence). Absent when CoreFinder was not asked for, and
 * when the Snakemake `corefinder_annotation` route ran it (that route writes no record).
 */
export interface CorefinderMetadata {
  status: 'completed' | 'skipped' | 'failed';
  reason?: string | null;
  error?: string | null;
  reused?: boolean | null;
  reused_from?: string | null;
  output_dir?: string | null;
  bgcs_enriched?: number | null;
  /** How many of the BGCs it enriched no detector called (T611's guard; none is made since T823): CoreFinder's answer for them is kept as evidence only, see `CorefinderEvidenceOnly`. Written only when above 0. */
  bgcs_evidence_only?: number | null;
}

/**
 * `ConsolidatedBGC.metadata.corefinder_evidence` (T611; data dictionary §2.J): CoreFinder's answer for a BGC no BGC Mining detector called (none is made since T823: a guard),
 * kept as evidence only: it adds no tool prediction and changes neither `consensus_class` nor
 * `consensus_tier`. `raw_class` is CoreFinder's product class as it answered, `mapped_class` the canonical class it maps to. The labels of
 * the genes stay on the genes. Absent on a BGC a detector called and in a report written before T611. Not read by any view.
 */
export interface CorefinderEvidenceOnly {
  tool_name: 'CoreFinder';
  role: 'evidence_only';
  bgc_id: string;
  original_id: string;
  raw_class: string;
  mapped_class: string;
  start: number;
  end: number;
  core_genes: string[];
  tailoring_genes: string[];
  method?: MethodLabel | null;
  rule: MethodLabel;
  rule_version: string;
  reason: string;
}

/**
 * `JobParameters.chemical_structure.routing` (T235): the structure routing's two constants as a web job ran them, a copy of
 * `TOOL_DEFAULTS["structure_routing"]` (no option anywhere sets them): `min_at_modules` (gate G1) and `assembly_cap`
 * (the most RAIChU assemblies per BGC where the A-domain predictors disagree, the headline included). The same two
 * numbers as the Chemical Structure report's `routing` (`RoutingProvenance`).
 */
export type JobRoutingParameters = Pick<RoutingProvenance, 'min_at_modules' | 'assembly_cap'>;

/**
 * `ConsolidatedSampleReport.metadata.parameters`: what a run was asked for (data dictionary §1.C). A web job writes the thresholds it ran with
 * (T126, decision 21; `source` `funsuite-web`) with a section for every step; a CLI or Snakemake consolidation writes the shorter record of
 * what it knew (T448; `source` `funsuite-cli` / `funsuite-snakemake`): `bgc_mining` only, and `mining_tools` absent when the command was not told the
 * tools. Absent in reports from before T126 (web) and T448 (CLI, Snakemake). `utils/toolStates.ts` reads `bgc_mining.mining_tools` and the
 * `run` flags, `utils/genePrediction.ts` `gene_prediction` and `utils/hostContext.ts` `bgc_annotate.host_context`; the type names the rest so one that reads it can.
 * `bgc_mining`, `chemical_structure`, `chemical_classification` and `bioactivity_properties` (keyed by the step id since
 * T252) hold one object per tool or stage (`fbgm`, `bigscape`, `npclassifier`, ...), copied from the defaults the steps
 * read (`TOOL_DEFAULTS` and the constants and settings classes beside it); `chemical_structure.routing` (T235) is the
 * structure routing's two constants. `bgc_annotate` (T266) names the annotators the job ran (the defaults, `[]` while none
 * is built), the step it ran beside (`chemical_structure`) and the CPUs it was given (the job's whole allocation).
 */
export interface JobParameters {
  /** `funsuite-web` (the web runner), `funsuite-cli` or `funsuite-snakemake` (T448: the consolidation of a command). */
  source: string;
  /** Says what the values are: a web job's documented defaults in force when it started, a command's the values it knew when it consolidated. */
  basis: string;
  /** The job's CPU allocation; `null` for a command that used every available CPU or whose thread counts differ (T448). */
  cpus: number | null;
  /**
   * Opt-in Gene Prediction (T553): `{ requested: false }` for a job whose box was not ticked; asked, the request (`strategy`, `host_models`, `offline`,
   * `host_models_file`, `max_sequence_bp`, `policy_version`). Absent in a dataset written before T553. Read by `utils/genePrediction.ts` only.
   */
  gene_prediction?: JsonObject;
  bgc_mining: JsonObject;
  /** The sections of the later steps: a web job's record only (T448: a command records its own in each step's report). */
  bgc_annotate?: JsonObject;
  chemical_structure?: JsonObject & { routing?: JobRoutingParameters };
  chemical_classification?: JsonObject;
  bioactivity_properties?: JsonObject;
  /** `method` labels the dataset already records, by tool name; a tool without one is absent. */
  tool_methods: Record<string, string[]>;
}

/**
 * `ConsolidatedSampleReport.metadata.tool_runs[<tool>]` (T141; data dictionary §1): what one parser
 * that found its output produced. `predictions` is the number of raw predictions it returned: 0 for
 * a tool that ran and called nothing, and always 0 for starfish, which calls no BGC. `notes` are the
 * sentences the parser or the consolidation recorded about input it did not turn into a prediction
 * (CASSIS: each anchor that gave no cluster; starfish: how many candidate captains it read).
 */
export interface ToolRun {
  predictions: number;
  notes: string[];
}

/**
 * Free-form report provenance; `bigscape` (T64), `parameters` (T126), `tool_runs` (T141) and
 * `captain_max_distance_bp` (T192) are the typed keys. `tool_runs` is keyed by the names of
 * `tools_detected`; it is absent in a report written before T141 and has no entry for a tool that only
 * annotates (CoreFinder). `utils/toolRuns.ts` reads it. `captain_max_distance_bp` is the whole number
 * of bp a `mobilome.nearest_captain` was kept under, whichever path ran the consolidation (CLI,
 * Snakemake, web); absent in a report written before T192.
 */
export type ReportMetadata = JsonObject & { bigscape?: BigscapeMetadata | null; mibig_blast?: MibigBlastMetadata | null; corefinder?: CorefinderMetadata | null; parameters?: JobParameters | null; tool_runs?: Record<string, ToolRun> | null; captain_max_distance_bp?: number | null; step_status?: StepStatusRecord | null; step_provenance?: StepProvenanceRecord | null; step_toolchain?: StepToolchainRecord | null; gene_prediction?: GenePredictionSummary | null };

// ---------------------------------------------------------------------------------------------------------------------
// Step status levels (T452, audit C19, Claude Science Q9.4): ONE word for each step, written by the step in its own report
// (`step_status`) and copied by the server's merge into `metadata.step_status` of the dataset, by step id (snake_case:
// `bgc_mining` ... `bioactivity_properties`). `complete`: every asked tool returned a result for every eligible item;
// `degraded`: the output was made but at least one eligible item lacks a result from an asked tool (the counts and the reasons
// the step recorded say which); `failed`: no output was made, or a required tool failed. A report written before the field has none:
// the web reads it as "not recorded" (`utils/stepStatus.ts`, the one reader) and never infers a level. Read only there.
// ---------------------------------------------------------------------------------------------------------------------

export type StepStatusLevel = 'complete' | 'degraded' | 'failed';
export type StepToolState = 'answered' | 'degraded' | 'failed' | 'no_items' | 'not_requested';
export type StepStatusUnit = 'bgc' | 'tool_run';

// The provenance of one answer of a REST service (ClassyFire, Deep-PK): never reproducible. `response_sha256` is the SHA-256 of the
// response body exactly as received, `server_header` the HTTP `Server` header verbatim, `service_version` what the service states in its
// own answer (null where it states none). An answer cached before T452 has no hash and `note` says so.
export interface RestResponse {
  reproducible: false;
  service: string;
  source: string | null;
  http_status: number | null;
  response_sha256: string | null;
  response_bytes: number | null;
  server_header: string | null;
  service_version: string | null;
  retrieved_at: string | null;
  note: string | null;
}

// What a step says of the REST service one of its tools used.
export interface RestServiceSummary {
  reproducible: false;
  service: string;
  answers: number;
  answers_with_hash: number;
  service_versions: string[];
  server_headers: string[];
  sources: string[];
  note: string;
}

// One distinct reason the step recorded for items that lack a result, and how many items carry it (`reason` null: the record names none).
export interface StepStatusReason {
  reason: string | null;
  http_status: number | null;
  count: number;
}

// How one tool of a step fared. `eligible`, `answered` and `missing` are null for a tool whose run is one item (an annotator, a mining tool).
export interface StepToolStatus {
  tool: string;
  label: string;
  state: StepToolState;
  required: boolean;
  supporting: boolean;
  eligible: number | null;
  answered: number | null;
  missing: number | null;
  reasons: StepStatusReason[];
  note: string | null;
  // A sentence the step says about answers it counted as answered (T462: ClassyFire's class of N BGCs is of the compound without
  // stereochemistry); never changes the level. null: nothing to say.
  caveat: string | null;
  rest: RestServiceSummary | null;
}

export interface StepStatus {
  level: StepStatusLevel;
  method: MethodLabel;
  unit: StepStatusUnit;
  summary: string;
  tools: StepToolStatus[];
}

// `metadata.step_status` of the dataset: the status each step recorded, by snake_case step id; a step without an entry recorded none.
export type StepStatusRecord = Partial<Record<'gene_prediction' | 'bgc_mining' | 'bgc_annotate' | 'chemical_structure' | 'chemical_classification' | 'bioactivity_properties', StepStatus>>;

/**
 * The FunSuite code that wrote one step's report (T651; `StepProvenance` of `models.py`, data dictionary §16.P.1): the three keys a step stamps in the `metadata` of its own
 * report, copied by the server's merge into `ReportMetadata.step_provenance` by step id. `funsuite_commit` is the 40 (or 64) hex digits of the checkout's HEAD or `not_available`;
 * `funsuite_dirty` / `funsuite_dirty_files` are `null` where git could not say. A step whose report predates T651 has no entry (not recorded, never inferred). No view reads it yet;
 * `final_report` of the final output and the manifest's `run` block name a tree whose steps ran at different commits.
 */
export interface StepProvenance {
  funsuite_commit: string;
  funsuite_dirty: boolean | null;
  funsuite_dirty_files: number | null;
}

export type StepProvenanceRecord = Partial<Record<'gene_prediction' | 'bgc_mining' | 'bgc_annotate' | 'chemical_structure' | 'curated_join' | 'chemical_classification' | 'bioactivity_properties', StepProvenance>>;

/**
 * The environments and databases the tools of a step ran with (T745; `StepToolchain` and its parts in `models.py`, data dictionary §16.P.2 to §16.P.5): captured at the step's pre-flight,
 * stamped in the `metadata.toolchain` of its own report and copied by the server's merge into `ReportMetadata.step_toolchain` by step id. A step whose report predates T745 has no entry (not
 * recorded, never inferred). No view reads it (decision 73: the page shows data, and this is provenance); the manifest's `run` block lists each environment and database once.
 */
export interface ToolchainEnvironment {
  variable: string;
  prefix: string | null;
  spec_sha256: string | null;
  spec_file: string | null;
}

export interface ToolchainDatabase {
  name: string;
  root: string;
  manifest: string;
  manifest_sha256: string | null;
  versions: Record<string, string | number | boolean>;
}

export interface ToolchainTool {
  tool: string;
  environments: ToolchainEnvironment[];
  databases: ToolchainDatabase[];
  versions: Record<string, string> | null;
  problems: string[];
}

export interface StepToolchain {
  method: string;
  tools: ToolchainTool[];
}

export type StepToolchainRecord = Partial<Record<'gene_prediction' | 'bgc_mining' | 'bgc_annotate' | 'chemical_structure' | 'chemical_classification' | 'bioactivity_properties', StepToolchain>>;

// ---------------------------------------------------------------------------------------------------------------------
// Gene Prediction (T547, board decision 65, `docs/gene_prediction.md` §7, data dictionary §14): the report of the opt-in step that
// predicts the protein-coding genes of ONE small genomic sequence before BGC Mining (`gene_prediction/gene_prediction.json`,
// `GenePredictionReport` of `models.py`). The server's merge puts a summary of it into the dataset (`metadata.gene_prediction`,
// `GenePredictionSummary`) and its status level into `metadata.step_status.gene_prediction`. Coordinates are 1-based inclusive, strand 1 or -1.
// The web reads them in one place, `utils/genePrediction.ts` (T553), which added `gene_prediction` to `ReportMetadata`.
// ---------------------------------------------------------------------------------------------------------------------

export type GenePredictionRole = 'predictor' | 'protein_evidence' | 'consensus' | 'host_curation' | 'projection' | 'domain_scan' | 'family_finder';
export type GenePredictorState = 'answered' | 'failed' | 'not_requested';
export type GenePredictionInputFormat = 'genbank' | 'fasta';
export type GenePredictionGeneFlag = 'boundary_partial' | 'ambiguous_residues' | 'possible_truncation_at_lesion' | 'single_source' | 'lesion_in_intron' | 'weak_gene_model';
export type GenePredictionReportFlag = 'no_gene_predicted';
export type HostModelsSource = 'ncbi' | 'file' | 'none';
export type HostModelsStatus = 'used' | 'not_requested' | 'no_host' | 'no_annotation' | 'unavailable' | 'placement_failed';
export type HostLookupSource = 'option' | 'sample_sheet' | 'dblink' | 'starbase_comment' | 'organism_name' | 'file';
export type HostLookupOutcome = 'used' | 'not_given' | 'not_an_accession' | 'not_found' | 'no_annotation' | 'placement_failed' | 'unavailable' | 'not_same_strain';
// T587: what the check of a host assembly's species and strain found; only `same_species_and_strain` lets an assembly be a host.
export type HostIdentityVerdict = 'same_species_and_strain' | 'different_species' | 'species_not_assessed' | 'different_strain' | 'strain_not_recorded';
export type HostAnnotationSource = 'refseq' | 'genbank' | 'user_supplied';
export type CurationKind = 'host_recovered' | 'host_corrected' | 'host_confirmed' | 'host_model_conflict' | 'host_model_defect' | 'single_source' | 'supported_rescue' | 'homology_projected' | 'family_domain_choice';
// The related-species projection (T566; data dictionary §14.AB). How close a related species is to the input's organism (`unknown`: the input records no taxon, every organism is
// equal), where a projecting protein comes from, how the projection ended and what became of the NCBI fallback.
export type RelatedSpeciesRank = 'same_species' | 'same_genus' | 'same_family' | 'other' | 'unknown';
export type RelatedSpeciesSource = 'orthodb' | 'ncbi';
export type RelatedSpeciesState = 'applied' | 'not_requested' | 'skipped';
export type RelatedSpeciesFallbackState = 'not_needed' | 'not_applicable' | 'used' | 'no_assemblies' | 'unavailable';

// The input the guard accepted. `path` is provenance (absolute by design); the sha256 of the file's bytes is what BGC Mining compares.
export interface GenePredictionInput {
  path: string;
  file_format: GenePredictionInputFormat;
  record_id: string;
  length_bp: number;
  file_sha256: string;
  sequence_sha256: string;
  non_acgt_bp: number | null;
  organism: string | null;
  strain: string | null;
  taxonomy: string[];
  tax_id: string | null;
  method: MethodLabel;
}

// One tool the strategy is made of: installed by setup, run in this report, or opted out of at setup (never a failure).
export interface GenePredictionMember {
  tool: string;
  label: string;
  role: GenePredictionRole;
  installed: boolean;
  run: boolean;
  opted_out: boolean;
}

// One tool of the strategy as the report records it: its state, the reasons when it failed or was not asked, and the facts of its run.
export interface GenePredictorRun {
  tool: string;
  label: string;
  role: GenePredictionRole;
  state: GenePredictorState;
  required: boolean;
  reasons: StepStatusReason[];
  note: string | null;
  method: MethodLabel | null;
  version: string | null;
  commit: string | null;
  model_name: string | null;
  model_sha256: string | null;
  argv: string[];
  parameters: JsonObject;
  genes_called: number | null;
  /** T766: the kept genes that resulted from the tool, by the one rule of `gene_prediction/genes_per_tool.py`; `null`: not recorded, or nothing to count. */
  genes_kept: number | null;
  /** T766: the kept genes the tool's evidence supports (miniprot: an intact alignment has the gene's CDS structure; host-genome models: a lifted host model has it); `null`: not recorded, or nothing to count. */
  genes_supported: number | null;
  wall_time_s: number | null;
  raw_dir: string | null;
}

// One CDS segment of a gene model, ascending whatever the strand (1-based inclusive); `phase` is the GFF3 phase.
export interface GenePredictionSegment {
  start: number;
  end: number;
  phase: 0 | 1 | 2 | null;
}

// A tool that proposed the gene model as it stands.
export interface PredictedGeneSource {
  tool: string;
  method: MethodLabel;
  candidate_id: string | null;
}

// What backs a gene model; a count the step did not make is null (not recorded), never 0.
export interface PredictedGeneSupport {
  method: MethodLabel;
  predictors_agreeing: number | null;
  protein_alignments_intact: number | null;
  protein_alignments_lesion: number | null;
}

// The protein of a related species a `homology_projected` gene was projected from (T566). `rank` is the closeness of its organism to the input's; `identity` and `query_coverage`
// are miniprot's numbers for the alignment, `references` how many aligned proteins gave this very CDS structure.
export interface ProjectedFrom {
  protein: string;
  organism: string | null;
  taxon_id: string | null;
  source: RelatedSpeciesSource;
  assembly_accession: string | null;
  rank: RelatedSpeciesRank;
  identity: number | null;
  query_coverage: number | null;
  references: number | null;
  alignment_id: string | null;
  method: MethodLabel;
}

// One intact protein-coding gene model Gene Prediction kept. `partial_5` / `partial_3` mark an ORF cut by the sequence end (transcript orientation).
export interface PredictedGene {
  locus_tag: string;
  start: number;
  end: number;
  strand: 1 | -1;
  segments: GenePredictionSegment[];
  codon_start: 1 | 2 | 3;
  partial_5: boolean;
  partial_3: boolean;
  protein_key: string;
  sources: PredictedGeneSource[];
  support: PredictedGeneSupport | null;
  flags: GenePredictionGeneFlag[];
  curation: CurationKind | null;
  host_source: HostAnnotationSource | null;
  /** The protein of a related species the gene was projected from (T566); null for every other gene. */
  projected_from: ProjectedFrom | null;
  /** The family-domain choice behind a gene at a locus of one of starfish's families (T570); null for every other gene. */
  family: PredictedGeneFamily | null;
}

// What the family-domain choice did for a kept gene (T570; data dictionary §14.AD): `kept` = the model the combination had is the chosen one, `replaced` = it replaced the combination's model, `adopted` = a gene where the locus had none.
export type FamilyChoiceKind = 'kept' | 'replaced' | 'adopted';
// The families of the locus, the share of the family HMM the gene's protein covers (0 to 1), the HMM that covered most, what the choice did and the choice record's id.
export interface PredictedGeneFamily {
  families: StarfishFamilyKey[];
  domain_coverage: number | null;
  profile: string | null;
  choice: FamilyChoiceKind;
  site: string;
  method: MethodLabel;
}

// A candidate the intact-model gate rejected, with the rule it broke.
export interface RejectedModel {
  tool: string;
  start: number;
  end: number;
  strand: 1 | -1;
  rule: string;
  reason: string;
  value: string | null;
  candidate_id: string | null;
}

// A locus with flagged protein alignments and no intact model: listed, never written as a feature.
export interface LesionLocus {
  start: number;
  end: number;
  strand: 1 | -1;
  alignments: number;
  signals: string[];
  tool: string | null;
  reason: string | null;
}

// A candidate that passed the gate and was not kept (a loser of the rescue rule).
export interface UnsupportedCandidate {
  tool: string;
  start: number;
  end: number;
  strand: 1 | -1;
  reason: string;
  overlaps_locus_tag: string | null;
  candidate_id: string | null;
}

export interface EvidenceFile {
  name: string;
  md5: string | null;
  sha256: string | null;
  size_bytes: number | null;
}

// The provenance of one protein-evidence set the run used (the OrthoDB partition, the light set, the MetaEuk database).
export interface EvidenceSetRecord {
  name: string;
  release: string | null;
  source: string | null;
  licence: string | null;
  filter: string | null;
  record_count: number | null;
  files: EvidenceFile[];
  details: JsonObject;
}

// One fetch of host-genome data at run time. `cached` = the answer came from the cache (`retrieved_at` is then the original date); `accession`
// is the accession.version the cache is keyed by and `kind` what the answer is; both null in a record written before T564.
export interface HostFetch {
  url: string;
  retrieved_at: string | null;
  size_bytes: number | null;
  sha256: string | null;
  cached: boolean;
  accession: string | null;
  kind: string | null;
}

// Where the input sequence lies on the host assembly. `route` is coordinates, contig or assembly; `identity` is the full-length identity
// (identical input bases over the input's length); the fields after `strand` are null in a record written before T564.
export interface HostPlacement {
  route: string;
  identity: number | null;
  accession: string | null;
  start: number | null;
  end: number | null;
  strand: 1 | -1 | null;
  alternate_placements: number | null;
  method: MethodLabel | null;
  aligner: string | null;
  parameters: string[];
  mismatches: number | null;
  inserted_bp: number | null;
  deleted_bp: number | null;
}

// The check of an assembly against the input's species (the NCBI taxon at the species rank) and strain (T587): both sides' taxon ids and strings and the verdict.
export interface HostIdentityCheck {
  verdict: HostIdentityVerdict;
  reason: string;
  input_organism: string | null;
  input_taxon_id: number | null;
  input_taxon_source: 'record' | 'name_lookup' | null;
  input_species_taxid: number | null;
  input_strain: string | null;
  assembly_organism: string | null;
  assembly_taxon_id: number | null;
  assembly_species_taxid: number | null;
  assembly_strains: string[];
  matched_strain: string | null;
  strain_missing_on: Array<'input' | 'assembly'>;
  method: MethodLabel;
}

// One step of the host lookup: where a host was looked for, what was found there and what came of it. `identity` (T587) is the species-and-strain check of the assembly examined (null before T587).
export interface HostLookupAttempt {
  source: HostLookupSource;
  value: string | null;
  outcome: HostLookupOutcome;
  reason: string | null;
  identity: HostIdentityCheck | null;
}

// The annotation the host models come from, as NCBI states it (verbatim; null = NCBI gives none).
export interface HostAnnotation {
  source: HostAnnotationSource;
  assembly_accession: string;
  assembly_name: string | null;
  organism: string | null;
  strain: string | null;
  name: string | null;
  provider: string | null;
  pipeline: string | null;
  status: string | null;
  release_date: string | null;
  paired_accession: string | null;
}

// The check of the lifted models' GFF3 by `gt gff3validator`.
export interface HostValidation {
  tool: string;
  version: string | null;
  ok: boolean;
  message: string | null;
  method: MethodLabel | null;
}

// The host-genome models of a run: where they came from, how the step ended and what was fetched.
export interface HostModelsRecord {
  source: HostModelsSource;
  status: HostModelsStatus;
  reason: string | null;
  annotation_source: HostAnnotationSource | null;
  assembly_accession: string | null;
  annotation_release: string | null;
  accessions: string[];
  placement: HostPlacement | null;
  fetches: HostFetch[];
  models_lifted: number | null;
  models_intact: number | null;
  defects_by_reason: Record<string, number>;
  requested: string | null;
  identified_by: HostLookupSource | null;
  lookup: HostLookupAttempt[];
  annotation: HostAnnotation | null;
  offline: boolean;
  models_in_span: number | null;
  models_clipped: number | null;
  models_indel_affected: number | null;
  translations_checked: number | null;
  translation_mismatches: number | null;
  validation: HostValidation | null;
}

// What happened to a locus when the consensus was curated.
export interface CurationRecord {
  kind: CurationKind;
  start: number;
  end: number;
  strand: 1 | -1;
  locus_tag: string | null;
  host_source: HostAnnotationSource | null;
  reason: string | null;
  intact_alignments: number | null;
  host_locus_tag: string | null;
  host_protein_id: string | null;
  host_accession: string | null;
  host_start: number | null;
  host_end: number | null;
  host_structure: string | null;
  prediction_structure: string | null;
  prediction_tool: string | null;
  prediction_candidate_id: string | null;
  replaced: string[];
  host_alignments: number | null;
  prediction_alignments: number | null;
  rule: string | null;
  value: string | null;
  method: MethodLabel | null;
  /** T566, `homology_projected`: the protein and organism the gene was projected from. */
  projected_from: ProjectedFrom | null;
}

// One annotated NCBI assembly whose protein set the projection fetched because the partition held no organism of the input's genus (T566).
export interface RelatedSpeciesFallback {
  accession: string;
  organism: string | null;
  taxon_id: string | null;
  annotation_source: HostAnnotationSource;
  annotation_release: string | null;
  refseq_category: string | null;
  rank: RelatedSpeciesRank;
  proteins: number;
  duplicates: number;
}

// What the related-species projection did (T566, data dictionary §14.AB): the closeness ranks used, the NCBI fallbacks with their accessions, the counts adopted and rejected.
export interface RelatedSpeciesRecord {
  state: RelatedSpeciesState;
  reason: string | null;
  method: MethodLabel;
  input_taxon_id: number | null;
  taxon_source: string | null;
  taxon_name: string | null;
  taxon_note: string | null;
  closeness: 'ranked' | 'unknown';
  input_species: string | null;
  input_genus: string | null;
  input_family: string | null;
  partition_by_rank: Record<string, number>;
  partition_genus_present: boolean | null;
  ncbi_fallback: RelatedSpeciesFallbackState;
  fallback_reason: string | null;
  fallbacks: RelatedSpeciesFallback[];
  fetches: HostFetch[];
  candidates: number;
  candidates_by_rank: Record<string, number>;
  evidence_only: number;
  gate_rejected: number;
  empty_loci: number;
  adopted: number;
  adopted_by_rank: Record<string, number>;
  lost_to_adopted: number;
  offline: boolean;
  parameters: JsonObject;
}

// starfish's six gene families in Gene Prediction (T569; data dictionary §14.AA). `tyr` is the YR family of the Starship captains.
export type StarfishFamilyKey = 'tyr' | 'duf3723' | 'fre' | 'myb' | 'nlr' | 'plp';
// How a family locus relates to the kept models: a kept model overlaps it on its strand (that model is its gene), or none does (an empty locus: never a gene).
export type StarfishLocusLink = 'kept_model' | 'no_kept_model';

// One locus `starfish annotate` found for a family: evidence for a locus, never a gene. 1-based inclusive coordinates.
export interface StarfishFamilyLocus {
  family: StarfishFamilyKey;
  starfish_gene: string;
  contig: string;
  start: number;
  end: number;
  strand: 1 | -1;
  metaeuk_bitscore: number | null;
  /** The family profile with the lowest full-sequence E-value in annotate's own hmmsearch table, verbatim. */
  profile: string | null;
  evalue: number | null;
  bitscore: number | null;
  /** Locus tags of the kept Gene Prediction models that overlap the locus on its strand; `[]` for an empty locus. */
  models: string[];
  link: StarfishLocusLink;
  link_method: MethodLabel;
  method: MethodLabel;
}

// What starfish did in Gene Prediction: the single-genome run directory BGC Mining reads when it skips starfish, the family loci and the toolkit. No starfish model is written as a gene.
export interface StarfishStepRecord {
  scope: 'single-genome';
  genome_id: string;
  run_dir: string;
  manifest_sha256: string;
  input_file_sha256: string;
  input_sequence_sha256: string;
  families: Record<string, number>;
  loci: StarfishFamilyLocus[];
  captains: number;
  sketch_merge_bp: number;
  family_hmmsearch_options: string[];
  tool_version: Record<string, string | null>;
  models_written: 0;
  captain_linking: MethodLabel;
  method: MethodLabel;
  notes: string[];
}

// How a Pfam domain locus relates to the kept models (T567; data dictionary §14.AC): a kept model overlaps it on its strand, it is empty and a starfish family's (registered as an uncurated domain feature, never a gene), or empty and another family's.
export type PfamLocusStatus = 'covered' | 'uncurated' | 'domain_only';

// One domain locus of the Pfam scan: the hits of one family on one strand merged within the gap. Evidence for a locus, never a gene. 1-based inclusive coordinates.
export interface PfamDomainLocus {
  locus_id: string;
  accession: string;
  name: string;
  description: string | null;
  strand: 1 | -1;
  start: number;
  end: number;
  hits: number;
  frames: number[];
  best_bitscore: number;
  best_i_evalue: number;
  mobile_element_like: boolean;
  starfish_family: StarfishFamilyKey | null;
  models: string[];
  status: PfamLocusStatus;
  method: MethodLabel;
  merge_method: MethodLabel;
  link_method: MethodLabel;
  class_method: MethodLabel;
}

// What the Pfam domain scan of the DNA did in Gene Prediction (T567; data dictionary §14.AC). No gene is made from a domain: `genes_from_domains` is 0.
export interface PfamScanRecord {
  state: 'applied';
  release: string;
  database_file: string;
  database_size: number;
  database_sha256: string;
  method: MethodLabel;
  parameters: JsonObject;
  segments: number;
  residues: number;
  hits: number;
  loci: number;
  covered: number;
  uncurated: number;
  domain_only: number;
  mobile_element_like: number;
  uncurated_by_family: Record<string, number>;
  mobile_list: JsonObject;
  starfish_list: JsonObject;
  genes_from_domains: 0;
  cpus: number;
  wall_time_s: number;
  loci_list: PfamDomainLocus[];
}

// The family-domain choice and the uncurated starfish-family domains (T570; data dictionary §14.AD).
// Where a candidate of the choice comes from; what the choice at one site did; how an uncurated domain was found; the state of its captain family.
export type FamilyCandidateSource = 'predictor' | 'host' | 'related_species' | 'repaired_projection';
export type FamilyChoiceOutcome = 'kept' | 'replaced' | 'adopted' | 'left_empty';
export type UncuratedDomainKind = 'pfam_domain' | 'starfish_yr_call';
export type CaptainFamilyState = 'starfish_family' | 'no_family_hit' | 'starfish_not_run' | 'not_applicable';

// A family locus: starfish's family loci and the Pfam hits of its families merged per strand. `covered` = a kept gene overlaps it on its strand, else `empty`. 1-based inclusive.
export interface FamilyLocusRecord {
  locus_id: string;
  strand: 1 | -1;
  start: number;
  end: number;
  families: StarfishFamilyKey[];
  starfish_genes: string[];
  pfam_accessions: string[];
  pfam_hits: number;
  state: 'covered' | 'empty';
  models: string[];
  method: MethodLabel;
}

// One candidate of a family-domain choice with its domain coverage (null: no HMM matched) and the predictors that proposed its CDS structure.
export interface FamilyCandidateScore {
  tool: string;
  candidate_id: string;
  source: FamilyCandidateSource;
  start: number;
  end: number;
  strand: 1 | -1;
  coverage: number | null;
  profile: string | null;
  predictors_sharing: number;
  chosen: boolean;
}

// What the family-domain choice decided at one site.
export interface FamilyChoice {
  site: string;
  locus_id: string;
  families: StarfishFamilyKey[];
  start: number;
  end: number;
  strand: 1 | -1;
  outcome: FamilyChoiceOutcome;
  kept_tool: string | null;
  kept_candidate_id: string | null;
  chosen_tool: string | null;
  chosen_candidate_id: string | null;
  chosen_source: FamilyCandidateSource | null;
  locus_tag: string | null;
  best_coverage: number | null;
  chosen_coverage: number | null;
  host_conflict: boolean;
  reason: string;
  /** How many candidates competed; `candidates` lists the chosen and the kept model and the best of the others (at most `max_listed_candidates`). */
  candidates_total: number;
  candidates: FamilyCandidateScore[];
  method: MethodLabel;
}

// A domain of a starfish family registered at its location in a locus with no kept gene: never a gene (no CDS, no translation, no locus tag).
export interface UncuratedDomain {
  feature_id: string;
  kind: UncuratedDomainKind;
  family: StarfishFamilyKey;
  accession: string | null;
  name: string;
  start: number;
  end: number;
  strand: 1 | -1;
  frame: number | null;
  bitscore: number | null;
  i_evalue: number | null;
  pfam_locus_id: string | null;
  starfish_gene: string | null;
  captain_family: string | null;
  family_evalue: number | null;
  family_bitscore: number | null;
  captain_family_state: CaptainFamilyState;
  status: 'uncurated';
  genbank_key: 'misc_feature';
  gff3_type: 'protein_hmm_match';
  method: MethodLabel;
  registration_method: MethodLabel;
}

// The Starship components of a Gene Prediction sequence (T628, board decision 72; data dictionary §14.AJ): one per locus of starfish's six gene families, with the state of the gene on it.
// `remnant` (domain hits and no kept gene), `disrupted` (a called lesion in the gene's CDS, in one of its introns or at its terminal stop codon), `truncated` (its protein covers too little of the
// family profile) or `intact`; one ordered rule, `funsuite-heuristic:starship-component-state`.
export type StarshipComponentState = 'intact' | 'disrupted' | 'truncated' | 'remnant';
export type LesionWhere = 'cds' | 'intron' | 'terminal_stop';
export type StarshipCaptainCall = 'called' | 'not_called' | 'starfish_not_run' | 'not_applicable';

export interface StarshipComponentProfile {
  source: 'starfish' | 'pfam';
  name: string;
  accession: string | null;
  bitscore: number | null;
  evalue: number | null;
  hits: number;
  method: MethodLabel;
}

export interface StarshipComponentLesion {
  call: string | null;
  signal: 'frameshift' | 'internal_stop';
  start: number;
  end: number;
  where: LesionWhere;
  intron_start: number | null;
  intron_end: number | null;
  alignments: number;
}

export interface StarshipComponent {
  component_id: string;
  family: StarfishFamilyKey;
  contig: string;
  locus_id: string;
  start: number;
  end: number;
  strand: 1 | -1;
  locus_tag: string | null;
  gene_start: number | null;
  gene_end: number | null;
  other_models: string[];
  profiles: StarshipComponentProfile[];
  domain_coverage: number | null;
  coverage_profile: string | null;
  coverage_floor: number;
  captain_call: StarshipCaptainCall;
  captain_family: string | null;
  captain_bitscore: number | null;
  captain_evalue: number | null;
  state: StarshipComponentState;
  state_reasons: string[];
  lesions: StarshipComponentLesion[];
  lesions_assessed: boolean;
  state_rule_version: string;
  method: MethodLabel;
}

// What Gene Prediction did with starfish's families beyond the gene models. No gene is made from a domain (`genes_from_domains` is 0).
export interface FamilyDomainRecord {
  state: 'applied' | 'failed';
  reason: string | null;
  parameters: JsonObject;
  hmm: JsonObject;
  loci: FamilyLocusRecord[];
  choices: FamilyChoice[];
  uncurated: UncuratedDomain[];
  repair: JsonObject;
  replaced: number;
  adopted: number;
  host_conflicts: number;
  genes_from_domains: 0;
  method: MethodLabel;
}

// The report of Gene Prediction. `flags` holds `no_gene_predicted` for zero kept genes that are a result; `step_status` null = not recorded.
export interface GenePredictionReport {
  sample_id: string;
  created_at: string;
  input: GenePredictionInput;
  max_sequence_bp_used: number;
  strategy: string;
  strategy_members: GenePredictionMember[];
  policy_version: string;
  predictors: GenePredictorRun[];
  genes: PredictedGene[];
  rejected: RejectedModel[];
  deferred_lesion_loci: LesionLocus[];
  unsupported_candidates: UnsupportedCandidate[];
  evidence: EvidenceSetRecord[];
  host_models: HostModelsRecord | null;
  curation: CurationRecord[];
  /** The related-species projection (T566); null = not recorded (a report written before it). */
  related_species: RelatedSpeciesRecord | null;
  /** starfish's gene families (T569); null = the report records no starfish run (written before T628, when starfish was opt-in in Gene Prediction; every Gene Prediction run asks for it now). */
  starfish: StarfishStepRecord | null;
  /** The candidate captains on Gene Prediction's genes, in the shape BGC Mining's starfish run writes. */
  starfish_captains: StarfishCaptain[];
  /** The Pfam domain scan of the DNA (T567); null = not recorded (a report written before it, or a scan that failed). */
  pfam_scan: PfamScanRecord | null;
  /** The family-domain choice and the uncurated starfish-family domains (T570); null = not recorded (a report written before it, or a run with neither starfish nor the Pfam scan). */
  family_domain: FamilyDomainRecord | null;
  /** The Starship components (T628, data dictionary §14.AJ): one per locus of starfish's six gene families. `null`: not recorded (a report written before T628, or components that could not be built); `[]`: recorded, none. */
  starship_components: StarshipComponent[] | null;
  flags: GenePredictionReportFlag[];
  metadata: JsonObject;
  step_status: StepStatus | null;
}

// One tool of the strategy as the dataset summarises it. `genes_called`, `method` and `note` are the run record's (added by T553; absent in a summary written before it); `genes_kept` and `genes_supported` are T766's; `evidence_models` is T790's; `evidence_loci` is T815's.
export interface GenePredictorSummary {
  tool: string;
  label: string;
  role: GenePredictionRole;
  state: GenePredictorState;
  version: string | null;
  genes_called?: number | null;
  /** T766 (absent in a summary written before it): the two counts of the kept genes of `GenePredictorRun`, counted by the producer. */
  genes_kept?: number | null;
  genes_supported?: number | null;
  /** T790 (absent in a summary written before it): for a protein-evidence tool the number of models its run record holds (MetaEuk's `predictions`, miniprot's `candidates`); never genes. `null`: not recorded or not such a tool. */
  evidence_models?: number | null;
  /** T815 (absent in a summary written before it): for starfish (`family_finder`) its family loci and for the Pfam scan (`domain_scan`) its domain loci; never genes. `null`: not recorded or not such a tool. */
  evidence_loci?: number | null;
  method?: string | null;
  note?: string | null;
}

/** The stage of Gene Prediction's strategy that decided a kept gene (T815, `GenePredictionSummary.genes_by_stage`), in the order the strategy runs them. */
export type GeneStage = 'consensus' | 'host_model' | 'rescue' | 'projection' | 'family_domain_choice';

// Whether the flag `weak_gene_model` of a summary is the producer's or derived from the recorded counts when the summary was made (T790; data dictionary §14.R).
export type WeakFlagSource = 'recorded' | 'derived';

// What backs one kept gene model (`GenePredictionSummary.gene_support`, T790; data dictionary §14.AL): the gene record's own facts and the verdict of `weak_gene_model.py`'s one function.
// A count the report does not record is `null` (not assessed, never 0); `weak` is `true` (weak), `false` (supported, or proposed by no predictor) or `null` (not assessed).
export interface GeneModelSupport {
  locus_tag: string;
  start: number;
  end: number;
  sources: string[];
  predictors_agreeing: number | null;
  protein_alignments_intact: number | null;
  curation: CurationKind | null;
  host_supported: boolean;
  projected: boolean;
  flags: GenePredictionGeneFlag[];
  weak: boolean | null;
}

// The gate's rejections of one rule (T553): the rule's id, how many models it rejected and the sentence the report gives the first of them.
export interface GeneRejectionSummary {
  rule: string;
  count: number;
  reason: string | null;
}

// The host-genome models of a run as the dataset summarises them (T553): the host found, the annotation it came from, where the sequence lies
// on it and the counts. `requests_made` + `answered_from_cache` is the number of fetches the report records.
export interface GenePredictionHostSummary {
  source: HostModelsSource;
  status: HostModelsStatus;
  reason: string | null;
  requested: string | null;
  identified_by: HostLookupSource | null;
  offline: boolean;
  annotation_source: HostAnnotationSource | null;
  assembly_accession: string | null;
  assembly_name: string | null;
  annotation_name: string | null;
  annotation_provider: string | null;
  annotation_pipeline: string | null;
  annotation_release: string | null;
  organism: string | null;
  strain: string | null;
  placement_route: string | null;
  placement_identity: number | null;
  placement_accession: string | null;
  placement_start: number | null;
  placement_end: number | null;
  placement_strand: 1 | -1 | null;
  models_in_span: number | null;
  models_lifted: number | null;
  models_intact: number | null;
  defects_by_reason: Record<string, number>;
  requests_made: number;
  answered_from_cache: number;
}

// `metadata.gene_prediction` of the dataset the web loads: Gene Prediction summarised by the server's merge when the sample has a report.
// Every field after `status_level` was added by T553 and is absent in a summary written before it (`utils/genePrediction.ts` is the one reader).
export interface GenePredictionSummary {
  strategy: string;
  policy_version: string;
  max_sequence_bp_used: number;
  input_record_id: string;
  input_length_bp: number;
  gene_count: number;
  predictors: GenePredictorSummary[];
  flags: GenePredictionReportFlag[];
  status_level: StepStatusLevel | null;
  input_format?: GenePredictionInputFormat | null;
  input_organism?: string | null;
  input_strain?: string | null;
  non_acgt_bp?: number | null;
  locus_tag_scheme?: string | null;
  gene_flags?: Record<string, number>;
  rejected_count?: number;
  rejected_by_rule?: GeneRejectionSummary[];
  deferred_lesion_loci?: number;
  unsupported_candidates?: number;
  host_models?: GenePredictionHostSummary | null;
  curation_by_kind?: Record<string, number>;
  read_by_bgc_mining?: boolean | null;
  /** The report's Starship components (T628). Absent or `null` is "not recorded" (a report written before T628, or components that could not be built: see `starship_components_error`), `[]` recorded and none. */
  starship_components?: StarshipComponent[] | null;
  starship_components_error?: string | null;
  /** T790 (absent or `null` in a summary written before it, and `null` when the report holds no kept gene): what backs each kept gene model, in the report's order. Read by `utils/genePrediction.ts` `geneSupportView` alone. */
  gene_support?: GeneModelSupport[] | null;
  /** T790: `recorded` when Gene Prediction stamped the flag `weak_gene_model` itself, `derived` when the summary derived it from the recorded counts (a report written before the flag). */
  weak_flag_source?: WeakFlagSource | null;
  /** T815 (absent or `null` in a summary written before it): the kept genes by the stage that decided each, every stage with a count (`0` included); the stages add up to `gene_count`. */
  genes_by_stage?: Partial<Record<GeneStage, number>> | null;
}

// One Gene Prediction file the server offers as a download (T553; `GET /api/results/gene-prediction-files`).
export interface GenePredictionFile {
  role: string;
  name: string;
  kind: string;
  size_bytes: number;
}

// The body of `GET /api/results/gene-prediction-files?sample=` (T553): the files of the sample's `gene_prediction/` directory that are there.
export interface GenePredictionFiles {
  sample: string;
  dir: string;
  files: GenePredictionFile[];
}

export interface ConsolidatedSampleReport {
  sample_id: string;
  assembly_id: string;
  created_at: string;
  /**
   * The mining tools whose output the consolidation found and parsed (and CoreFinder when its gene
   * roles reached a BGC). A tool that ran and predicted nothing is listed, so this is not "tools
   * that contributed a prediction": `metadata.tool_runs` holds each tool's count (T141).
   */
  tools_detected: string[];
  total_consolidated_bgcs: number;
  tier_summary: Record<string, number>;
  class_summary: Record<string, number>;
  bgcs: ConsolidatedBGC[];
  /** The genes of a Gene Prediction sequence that no BGC lists: BGC Annotate annotates them with the genes of the BGCs. Absent or `null` is "not recorded" (an input that did not come from Gene Prediction and was not consolidated with `--every-gene`, whose `metadata.every_gene` `{ sequences, length_bp, genes }` records the genome, or a report written before they were recorded), `[]` a Gene Prediction input whose every gene a BGC lists. */
  genes_outside_bgcs?: OutsideBgcGene[] | null;
  /** Candidate captains of the starfish run; absent in reports written before T77. */
  starfish_captains?: StarfishCaptain[];
  /** The `tyr`-family genes of a Gene Prediction sequence with their Pfam / starfish evidence (T621); absent or `[]` for any other input and in reports written before it. */
  starship_captain_candidates?: StarshipCaptainCandidate[];
  /** The Starship components of Gene Prediction, one per family locus of starfish's six families (T628); absent or `null` is "not recorded" (an input that did not come from Gene Prediction, or a report written before T628). */
  starship_components?: StarshipComponent[] | null;
  species?: string;
  strain?: string;
  organism?: string;
  taxonomy?: string[];
  tax_id?: string;
  /** BGC Mining's status level (T452); absent in a report written before it. */
  step_status?: StepStatus | null;
  metadata?: ReportMetadata;
}
